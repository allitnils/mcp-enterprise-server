"""Confluence read-only resource tools."""
from typing import Any

import httpx
import structlog
from bs4 import BeautifulSoup

from mcp_enterprise.auth import AtlassianAuth

log = structlog.get_logger()

MAX_RESULTS = 25
MAX_BODY_CHARS = 8000   # keep context windows manageable


class ConfluenceClient:
    def __init__(self, base_url: str, auth: AtlassianAuth) -> None:
        self._api = f"{base_url.rstrip('/')}/wiki/rest/api"
        self._auth = auth

    async def _get(self, path: str, params: dict | None = None) -> Any:
        headers = await self._auth.headers()
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(f"{self._api}{path}", headers=headers, params=params or {})
            resp.raise_for_status()
            return resp.json()

    async def search(self, cql: str, max_results: int = MAX_RESULTS) -> list[dict]:
        log.info("confluence.search", cql=cql)
        data = await self._get("/content/search", {
            "cql": cql,
            "limit": min(max_results, MAX_RESULTS),
            "expand": "space,excerpt",
        })
        return [
            {
                "id":      r.get("id", ""),
                "title":   r.get("title", ""),
                "space":   r.get("space", {}).get("name", ""),
                "type":    r.get("type", ""),
                "excerpt": _strip_html(r.get("excerpt", "")),
                "url":     r.get("_links", {}).get("webui", ""),
            }
            for r in data.get("results", [])
        ]

    async def get_page(self, page_id: str) -> dict:
        log.info("confluence.get_page", id=page_id)
        data = await self._get(f"/content/{page_id}", {
            "expand": "body.storage,space,version,ancestors",
        })
        html = data.get("body", {}).get("storage", {}).get("value", "")
        text = _strip_html(html)[:MAX_BODY_CHARS]
        return {
            "id":       page_id,
            "title":    data.get("title", ""),
            "space":    data.get("space", {}).get("name", ""),
            "version":  data.get("version", {}).get("number", 1),
            "url":      data.get("_links", {}).get("webui", ""),
            "content":  text,
            "truncated": len(_strip_html(html)) > MAX_BODY_CHARS,
        }

    async def list_spaces(self) -> list[dict]:
        log.info("confluence.list_spaces")
        data = await self._get("/space", {"limit": 100, "status": "current"})
        return [
            {"key": s["key"], "name": s["name"], "type": s.get("type", "")}
            for s in data.get("results", [])
        ]


def _strip_html(html: str) -> str:
    """Convert HTML to readable plain text."""
    if not html:
        return ""
    soup = BeautifulSoup(html, "html.parser")
    # Preserve headings and list structure
    for tag in soup.find_all(["h1", "h2", "h3", "h4"]):
        tag.insert_before("\n\n## ")
        tag.append("\n")
    for tag in soup.find_all("li"):
        tag.insert_before("\n- ")
    for tag in soup.find_all("p"):
        tag.append("\n")
    return " ".join(soup.get_text(separator=" ").split())
