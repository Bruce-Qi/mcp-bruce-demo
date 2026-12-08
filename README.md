# MCP Bruce Demo (`BruceGreetingService`)

A lightweight Model Context Protocol (MCP) demo server built with the official Python `mcp` SDK (`StreamableHTTP` transport), featuring:

- **Per-user Token Authentication** (`Authorization` header or `token` query parameter)
- **Scope-based Authorization** (`greeting:read`, `greeting:admin`)
- **Sliding-window Rate Limiting** per user (`20 req/min` for `bruce`, `2 req/min` for `alice`)
- **`say_hello(name)` Tool** returning a personalized greeting, server local time, client IP, and server IP

## Project Structure

```text
mcp-bruce-demo/
├── server.py          # MCP server with auth, rate limiting, and say_hello tool
├── requirements.txt   # Python dependencies
├── .gitignore         # Ignores virtual environments and local caches
└── README.md          # Project documentation
```

## Starting the Server

### Option 1: Using `uv` (Recommended)

```bash
uv run --with "mcp[cli]" --with uvicorn --with pydantic server.py
```

### Option 2: Using `pip` and a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python server.py
```

Once started, the server listens on `http://0.0.0.0:8000` with the MCP endpoint at `http://127.0.0.1:8000/mcp`.

### Demo Users

See `USER_TOKENS_DB` in `server.py` for the preconfigured demo tokens:
- `bruce`: scopes `greeting:read`, `greeting:admin` (`20 req/min`)
- `alice`: scope `greeting:read` (`2 req/min`)

## Calling from MCP Clients

Use one of the demo tokens defined in `USER_TOKENS_DB` in `server.py`.

### 1. Claude Desktop

Add an MCP server entry in your Claude Desktop configuration file (`claude_desktop_config.json`):
- **Endpoint**: `http://127.0.0.1:8000/mcp`
- **Authentication**: Pass the token via the `Authorization` header (`Bearer <token>`) or the `token` query parameter.
- If your Claude Desktop version requires a stdio bridge, use `mcp-remote` with the endpoint URL above.

### 2. Claude Code / Cursor / Windsurf

Register an HTTP (`StreamableHTTP`) MCP server pointing to `http://127.0.0.1:8000/mcp` with the `Authorization` header or `token` query parameter.

### 3. Tool Invocation

Call `say_hello` with `{"name": "Bruce"}` to receive a greeting containing the name, server local time, client IP, and server IP.
