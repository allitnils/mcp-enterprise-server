"""Jira read-only resource tools."""
from typing import Any

import httpx
import structlog

from mcp_enterprise.auth import AtlassianAuth

log = structlog.get_logger()

MAX_RESULTS = 50


class JiraClient:
    def __init__(self, base_url: str, auth: AtlassianAuth) -> None:
        # Atlassian Cloud REST API v3 base
        self._api = f"{base_url.rstrip('/')}/rest/api/3"
        self._auth = auth

    async def _get(self, path: str, params: dict | None = None) -> Any:
        headers = await self._auth.headers()
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(f"{self._api}{path}", headers=headers, params=params or {})
            resp.raise_for_status()
            return resp.json()

    async def search_issues(self, jql: str, max_results: int = MAX_RESULTS) -> list[dict]:
        log.info("jira.search_issues", jql=jql)
        data = await self._get("/search", {
            "jql": jql,
            "maxResults": min(max_results, MAX_RESULTS),
            "fields": "summary,status,assignee,priority,labels,issuetype,created,updated,resolution",
        })
        return [_flatten_issue(i) for i in data.get("issues", [])]

    async def get_issue(self, issue_key: str) -> dict:
        log.info("jira.get_issue", key=issue_key)
        data = await self._get(f"/issue/{issue_key}", {
            "fields": "summary,description,status,assignee,reporter,priority,labels,"
                      "issuetype,created,updated,resolution,comment,issuelinks,attachment",
        })
        return _flatten_issue(data, include_body=True)

    async def get_comments(self, issue_key: str, max_results: int = 20) -> list[dict]:
        log.info("jira.get_comments", key=issue_key)
        data = await self._get(f"/issue/{issue_key}/comment", {"maxResults": max_results, "orderBy": "-created"})
        return [
            {
                "author": c.get("author", {}).get("displayName", "Unknown"),
                "created": c.get("created", ""),
                "body": _adf_to_text(c.get("body", {})),
            }
            for c in data.get("comments", [])
        ]

    async def list_projects(self) -> list[dict]:
        log.info("jira.list_projects")
        data = await self._get("/project/search", {"maxResults": 100, "orderBy": "name"})
        return [
            {"key": p["key"], "name": p["name"], "type": p.get("projectTypeKey", "")}
            for p in data.get("values", [])
        ]


def _flatten_issue(issue: dict, include_body: bool = False) -> dict:
    f = issue.get("fields", {})
    out = {
        "key":       issue.get("key", ""),
        "summary":   f.get("summary", ""),
        "status":    f.get("status", {}).get("name", ""),
        "type":      f.get("issuetype", {}).get("name", ""),
        "priority":  f.get("priority", {}).get("name", ""),
        "assignee":  (f.get("assignee") or {}).get("displayName", "Unassigned"),
        "reporter":  (f.get("reporter") or {}).get("displayName", ""),
        "labels":    f.get("labels", []),
        "created":   f.get("created", ""),
        "updated":   f.get("updated", ""),
        "url":       f"https://yourorg.atlassian.net/browse/{issue.get('key', '')}",
    }
    if include_body:
        out["description"] = _adf_to_text(f.get("description") or {})
        out["linked_issues"] = [
            {"type": lnk.get("type", {}).get("name", ""), "key": (lnk.get("inwardIssue") or lnk.get("outwardIssue") or {}).get("key", "")}
            for lnk in f.get("issuelinks", [])
        ]
        out["attachments"] = [a.get("filename", "") for a in f.get("attachment", [])]
    return out


def _adf_to_text(node: dict | None) -> str:
    """Convert Atlassian Document Format to plain text — recursively."""
    if not node:
        return ""
    parts = []
    if node.get("type") == "text":
        parts.append(node.get("text", ""))
    for child in node.get("content", []):
        parts.append(_adf_to_text(child))
    return " ".join(p for p in parts if p).strip()
