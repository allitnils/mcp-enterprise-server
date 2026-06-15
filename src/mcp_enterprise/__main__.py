"""Entry point — supports stdio and HTTP/SSE transport modes."""
import asyncio
import os
import sys

from dotenv import load_dotenv

load_dotenv()


def main() -> None:
    transport = os.environ.get("MCP_TRANSPORT", "stdio").lower()
    if transport == "stdio":
        from mcp_enterprise.server import run_stdio
        asyncio.run(run_stdio())
    elif transport == "http":
        from mcp_enterprise.server import run_http
        host = os.environ.get("MCP_HOST", "0.0.0.0")
        port = int(os.environ.get("MCP_PORT", 8080))
        asyncio.run(run_http(host, port))
    else:
        print(f"Unknown MCP_TRANSPORT: {transport!r}. Use 'stdio' or 'http'.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
