import socket
import time
from collections import defaultdict
from contextvars import ContextVar
from datetime import datetime
from typing import Any
from urllib.parse import parse_qs

import uvicorn
from pydantic import AnyHttpUrl
from mcp.server.mcpserver import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings

RESOURCE_URL = "http://127.0.0.1:8000/mcp"
CLIENT_IP_CTX: ContextVar[str] = ContextVar("client_ip", default="unknown")


def get_server_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"


USER_TOKENS_DB: dict[str, dict[str, Any]] = {
    "tok_bruce_9f8a7b6c": {
        "client_id": "bruce",
        "scopes": ["greeting:read", "greeting:admin"],
        "rate_limit_per_min": 20,
        "enabled": True,
    },
    "tok_alice_1a2b3c4d": {
        "client_id": "alice",
        "scopes": ["greeting:read"],
        "rate_limit_per_min": 2,
        "enabled": True,
    },
}


class AvailabilityController:
    def __init__(self) -> None:
        self.service_enabled: bool = True
        self.request_logs: dict[str, list[float]] = defaultdict(list)

    def check_availability(self, client_id: str, limit_per_min: int) -> tuple[bool, str]:
        if not self.service_enabled:
            return False, "Service Unavailable: The endpoint is currently under maintenance."
        now = time.time()
        window_start = now - 60.0
        timestamps = [t for t in self.request_logs[client_id] if t > window_start]
        self.request_logs[client_id] = timestamps
        if len(timestamps) >= limit_per_min:
            return False, f"Rate Limit Exceeded: User '{client_id}' exceeded {limit_per_min} requests/min quota."
        self.request_logs[client_id].append(now)
        return True, "OK"


availability = AvailabilityController()


class PerUserTokenVerifier(TokenVerifier):
    async def verify_token(self, token: str) -> AccessToken | None:
        user_record = USER_TOKENS_DB.get(token)
        if not user_record or not user_record.get("enabled", False):
            return None
        return AccessToken(
            token=token,
            client_id=user_record["client_id"],
            scopes=user_record["scopes"],
            resource=RESOURCE_URL,
        )


mcp = MCPServer(
    "BruceGreetingService",
    token_verifier=PerUserTokenVerifier(),
    auth=AuthSettings(
        issuer_url=AnyHttpUrl("https://auth.example.com"),
        resource_server_url=AnyHttpUrl(RESOURCE_URL),
        required_scopes=["greeting:read"],
    ),
)


@mcp.tool()
def say_hello(name: str = "Bruce") -> str:
    """Return a greeting with the provided name, server local time, and client/server IP addresses."""
    access_token = get_access_token()
    if access_token is None:
        raise PermissionError("Unauthorized: Missing valid authentication context.")

    client_id = access_token.client_id
    user_record = USER_TOKENS_DB.get(access_token.token, {})

    if "greeting:read" not in access_token.scopes:
        raise PermissionError(f"Forbidden: User '{client_id}' lacks 'greeting:read' scope.")

    is_available, reason = availability.check_availability(
        client_id, user_record.get("rate_limit_per_min", 5)
    )
    if not is_available:
        raise RuntimeError(reason)

    clean_name = name.strip() or "Bruce"
    local_now = datetime.now().astimezone()
    formatted_time = local_now.strftime("%Y-%m-%d %H:%M:%S %Z (UTC%z)")
    client_ip = CLIENT_IP_CTX.get()
    server_ip = get_server_ip()
    return (
        f"hello {clean_name} | Local Time: {formatted_time} "
        f"| Client IP: {client_ip} | Server IP: {server_ip}"
    )


base_app = mcp.streamable_http_app()


async def app(scope, receive, send):
    if scope["type"] == "http":
        headers = list(scope.get("headers", []))
        has_auth = any(k.lower() == b"authorization" for k, _ in headers)
        if not has_auth:
            qs = parse_qs(scope.get("query_string", b"").decode("utf-8"))
            token_vals = qs.get("token")
            if token_vals:
                headers.append((b"authorization", f"Bearer {token_vals[0]}".encode("utf-8")))
                scope = dict(scope, headers=headers)

        header_map = {k.lower(): v.decode("utf-8", errors="ignore") for k, v in headers}
        forwarded_for = header_map.get(b"x-forwarded-for")
        if forwarded_for:
            client_ip = forwarded_for.split(",")[0].strip()
        elif scope.get("client"):
            client_ip = scope["client"][0]
        else:
            client_ip = "unknown"

        token_ctx = CLIENT_IP_CTX.set(client_ip)
        try:
            await base_app(scope, receive, send)
        finally:
            CLIENT_IP_CTX.reset(token_ctx)
        return

    await base_app(scope, receive, send)


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
