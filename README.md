# mcp-enterprise-server

A production-ready [Model Context Protocol (MCP)](https://modelcontextprotocol.io) server that exposes enterprise IT systems — Jira, Confluence, and a CMDB asset store — to AI agents and LLM clients with read-only, least-privilege access controls.

Built for organisations running Atlassian Cloud who want their AI assistants to query tickets, documentation, and infrastructure assets without granting write access or bypassing identity controls.

```
AI Agent (Claude / GPT / Cursor)
          │  MCP protocol (stdio or HTTP/SSE)
          ▼
 mcp-enterprise-server
          │
    ┌─────┼──────────────┐
    ▼     ▼              ▼
  Jira  Confluence   CMDB/Assets
  REST    REST        REST API
```

## Features

| Capability | Detail |
|---|---|
| **Jira** | Search issues (JQL), get issue detail, list projects, get comments |
| **Confluence** | Search pages (CQL), get page content (clean text), list spaces |
| **CMDB** | Get assets by type/label, search assets, get asset relationships |
| **Auth** | OAuth 2.0 client credentials — token cached and auto-refreshed |
| **Security** | Read-only by design. No write tools exposed. Schema validation on all inputs. |
| **Transport** | stdio (for Claude Desktop / local agents) and HTTP/SSE (for remote agents) |
| **Observability** | Structured JSON logging, request timing, error context |

## Quickstart

### 1. Install

```bash
pip install mcp-enterprise-server
# or from source:
git clone https://github.com/allitnils/mcp-enterprise-server
cd mcp-enterprise-server
pip install -e ".[dev]"
```

### 2. Configure

```bash
cp .env.example .env
```

```env
ATLASSIAN_BASE_URL=https://yourorg.atlassian.net
ATLASSIAN_CLIENT_ID=your-oauth-client-id
ATLASSIAN_CLIENT_SECRET=your-oauth-client-secret
ATLASSIAN_SCOPES=read:jira-work read:confluence-content.all read:jira-user

# Optional — CMDB (JSM Assets)
CMDB_WORKSPACE_ID=your-jsm-workspace-id

# Server mode
MCP_TRANSPORT=stdio        # or: http
MCP_HOST=0.0.0.0           # only used when MCP_TRANSPORT=http
MCP_PORT=8080              # only used when MCP_TRANSPORT=http
LOG_LEVEL=INFO
```

### 3. Run

**stdio mode** (Claude Desktop, local agents):

```bash
python -m mcp_enterprise
```

**HTTP/SSE mode** (remote agents, Docker):

```bash
MCP_TRANSPORT=http python -m mcp_enterprise
# or:
docker compose up
```

### 4. Connect to Claude Desktop

Add to `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "enterprise": {
      "command": "python",
      "args": ["-m", "mcp_enterprise"],
      "env": {
        "ATLASSIAN_BASE_URL": "https://yourorg.atlassian.net",
        "ATLASSIAN_CLIENT_ID": "...",
        "ATLASSIAN_CLIENT_SECRET": "..."
      }
    }
  }
}
```

## Available tools

### Jira

| Tool | Description |
|---|---|
| `jira_search_issues` | JQL search — returns key, summary, status, assignee, priority, labels |
| `jira_get_issue` | Full issue detail — description, comments, attachments list, linked issues |
| `jira_list_projects` | All accessible Jira projects with key, name, type |
| `jira_get_issue_comments` | Comments on a specific issue, paginated |

### Confluence

| Tool | Description |
|---|---|
| `confluence_search` | CQL search — returns title, space, URL, excerpt |
| `confluence_get_page` | Full page content as clean plain text (HTML stripped) |
| `confluence_list_spaces` | All accessible spaces with key, name, type |

### CMDB (JSM Assets)

| Tool | Description |
|---|---|
| `cmdb_search_assets` | Search assets by AQL (Assets Query Language) |
| `cmdb_get_asset` | Full asset detail — attributes, linked assets |
| `cmdb_list_object_types` | All object type schemas in the workspace |

## Example prompts

Once connected, you can ask your AI agent:

> "Find all open P1 incidents assigned to the infrastructure team in Jira"

> "Search Confluence for our network segmentation architecture documentation"

> "What assets are linked to server HOST-0042 in the CMDB?"

> "Summarise the last 5 comments on INFRA-1234"

## Security design

- **No write tools**: every tool is read-only. There are no create, update, or delete operations.
- **Token isolation**: OAuth tokens are held in memory only, never written to disk.
- **Input validation**: all tool parameters are validated against JSON schemas before execution.
- **Prompt injection defence**: page/issue content is sanitised before being returned to the agent.
- **Scope minimisation**: request only the OAuth scopes required — no admin scopes.

## Docker

```bash
docker compose up
```

The `docker-compose.yml` runs the server in HTTP/SSE mode on port 8080 with environment variables sourced from `.env`.

## Development

```bash
pip install -e ".[dev]"
pytest tests/ -v
```

## Licence

MIT — fork freely, adapt to your stack.
