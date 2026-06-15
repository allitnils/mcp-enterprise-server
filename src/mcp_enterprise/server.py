"""MCP server — tool registration and request dispatch."""
import json
import os
from typing import Any

import structlog
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

from mcp_enterprise.auth import AtlassianAuth
from mcp_enterprise.resources.jira import JiraClient
from mcp_enterprise.resources.confluence import ConfluenceClient
from mcp_enterprise.resources.cmdb import CMDBClient

log = structlog.get_logger()

# ---------------------------------------------------------------------------
# Tool schemas
# ---------------------------------------------------------------------------

TOOLS: list[Tool] = [
    Tool(
        name="jira_search_issues",
        description="Search Jira issues using JQL. Returns key, summary, status, assignee, priority, labels.",
        inputSchema={
            "type": "object",
            "properties": {
                "jql":         {"type": "string", "description": "JQL query string, e.g. 'project = INFRA AND status = Open'"},
                "max_results": {"type": "integer", "default": 20, "minimum": 1, "maximum": 50},
            },
            "required": ["jql"],
        },
    ),
    Tool(
        name="jira_get_issue",
        description="Get full detail for a Jira issue including description, comments, linked issues, and attachments.",
        inputSchema={
            "type": "object",
            "properties": {"issue_key": {"type": "string", "description": "Issue key, e.g. INFRA-1234"}},
            "required": ["issue_key"],
        },
    ),
    Tool(
        name="jira_get_issue_comments",
        description="Get comments for a Jira issue, newest first.",
        inputSchema={
            "type": "object",
            "properties": {
                "issue_key":   {"type": "string"},
                "max_results": {"type": "integer", "default": 10, "minimum": 1, "maximum": 50},
            },
            "required": ["issue_key"],
        },
    ),
    Tool(
        name="jira_list_projects",
        description="List all accessible Jira projects.",
        inputSchema={"type": "object", "properties": {}},
    ),
    Tool(
        name="confluence_search",
        description="Search Confluence pages using CQL. Returns title, space, URL, excerpt.",
        inputSchema={
            "type": "object",
            "properties": {
                "cql":         {"type": "string", "description": "CQL query, e.g. 'text ~ \"network segmentation\" AND space = ARCH'"},
                "max_results": {"type": "integer", "default": 10, "minimum": 1, "maximum": 25},
            },
            "required": ["cql"],
        },
    ),
    Tool(
        name="confluence_get_page",
        description="Get the full text content of a Confluence page by ID.",
        inputSchema={
            "type": "object",
            "properties": {"page_id": {"type": "string", "description": "Confluence page ID (numeric string)"}},
            "required": ["page_id"],
        },
    ),
    Tool(
        name="confluence_list_spaces",
        description="List all accessible Confluence spaces.",
        inputSchema={"type": "object", "properties": {}},
    ),
    Tool(
        name="cmdb_search_assets",
        description="Search CMDB assets using AQL (Assets Query Language).",
        inputSchema={
            "type": "object",
            "properties": {
                "aql":         {"type": "string", "description": "AQL query, e.g. 'objectType = Server AND label like \"prod\"'"},
                "max_results": {"type": "integer", "default": 20, "minimum": 1, "maximum": 50},
            },
            "required": ["aql"],
        },
    ),
    Tool(
        name="cmdb_get_asset",
        description="Get full details and linked assets for a CMDB object.",
        inputSchema={
            "type": "object",
            "properties": {"object_id": {"type": "string", "description": "CMDB object ID"}},
            "required": ["object_id"],
        },
    ),
    Tool(
        name="cmdb_list_object_types",
        description="List all object type schemas in the CMDB workspace.",
        inputSchema={"type": "object", "properties": {}},
    ),
]


def _build_clients() -> tuple[JiraClient, ConfluenceClient, CMDBClient | None]:
    base_url      = os.environ["ATLASSIAN_BASE_URL"]
    client_id     = os.environ["ATLASSIAN_CLIENT_ID"]
    client_secret = os.environ["ATLASSIAN_CLIENT_SECRET"]
    scopes        = os.environ.get(
        "ATLASSIAN_SCOPES",
        "read:jira-work read:confluence-content.all read:jira-user",
    ).split()

    auth = AtlassianAuth(client_id, client_secret, scopes)
    jira = JiraClient(base_url, auth)
    confluence = ConfluenceClient(base_url, auth)

    cmdb = None
    workspace_id = os.environ.get("CMDB_WORKSPACE_ID")
    if workspace_id:
        cmdb = CMDBClient(workspace_id, auth)

    return jira, confluence, cmdb


async def _dispatch(
    name: str,
    arguments: dict,
    jira: JiraClient,
    confluence: ConfluenceClient,
    cmdb: CMDBClient | None,
) -> Any:
    match name:
        case "jira_search_issues":
            return await jira.search_issues(arguments["jql"], arguments.get("max_results", 20))
        case "jira_get_issue":
            return await jira.get_issue(arguments["issue_key"])
        case "jira_get_issue_comments":
            return await jira.get_comments(arguments["issue_key"], arguments.get("max_results", 10))
        case "jira_list_projects":
            return await jira.list_projects()
        case "confluence_search":
            return await confluence.search(arguments["cql"], arguments.get("max_results", 10))
        case "confluence_get_page":
            return await confluence.get_page(arguments["page_id"])
        case "confluence_list_spaces":
            return await confluence.list_spaces()
        case "cmdb_search_assets":
            if not cmdb:
                return {"error": "CMDB_WORKSPACE_ID not configured"}
            return await cmdb.search_assets(arguments["aql"], arguments.get("max_results", 20))
        case "cmdb_get_asset":
            if not cmdb:
                return {"error": "CMDB_WORKSPACE_ID not configured"}
            return await cmdb.get_asset(arguments["object_id"])
        case "cmdb_list_object_types":
            if not cmdb:
                return {"error": "CMDB_WORKSPACE_ID not configured"}
            return await cmdb.list_object_types()
        case _:
            raise ValueError(f"Unknown tool: {name}")


async def run_stdio() -> None:
    jira, confluence, cmdb = _build_clients()
    server = Server("mcp-enterprise")

    @server.list_tools()
    async def list_tools():
        available = TOOLS if cmdb else [t for t in TOOLS if not t.name.startswith("cmdb_")]
        return available

    @server.call_tool()
    async def call_tool(name: str, arguments: dict):
        log.info("tool_call", tool=name)
        try:
            result = await _dispatch(name, arguments, jira, confluence, cmdb)
            return [TextContent(type="text", text=json.dumps(result, indent=2, default=str))]
        except Exception as exc:
            log.error("tool_error", tool=name, error=str(exc))
            return [TextContent(type="text", text=json.dumps({"error": str(exc)}))]

    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


async def run_http(host: str, port: int) -> None:
    """HTTP/SSE transport — requires mcp[http] extra."""
    try:
        from mcp.server.sse import SseServerTransport
        from starlette.applications import Starlette
        from starlette.routing import Route, Mount
        import uvicorn
    except ImportError:
        raise ImportError("Install mcp[http] and uvicorn for HTTP transport: pip install 'mcp[http]' uvicorn")

    jira, confluence, cmdb = _build_clients()
    server = Server("mcp-enterprise")

    @server.list_tools()
    async def list_tools():
        return TOOLS if cmdb else [t for t in TOOLS if not t.name.startswith("cmdb_")]

    @server.call_tool()
    async def call_tool(name: str, arguments: dict):
        log.info("tool_call", tool=name)
        try:
            result = await _dispatch(name, arguments, jira, confluence, cmdb)
            return [TextContent(type="text", text=json.dumps(result, indent=2, default=str))]
        except Exception as exc:
            log.error("tool_error", tool=name, error=str(exc))
            return [TextContent(type="text", text=json.dumps({"error": str(exc)}))]

    sse = SseServerTransport("/messages")
    app = Starlette(routes=[
        Route("/sse", endpoint=sse.handle_sse),
        Mount("/messages", app=sse.handle_post_message),
    ])

    log.info("Starting HTTP/SSE server", host=host, port=port)
    await uvicorn.Server(uvicorn.Config(app, host=host, port=port)).serve()
