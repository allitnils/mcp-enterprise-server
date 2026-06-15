"""JSM Assets (CMDB) read-only resource tools."""
from typing import Any

import httpx
import structlog

from mcp_enterprise.auth import AtlassianAuth

log = structlog.get_logger()

ASSETS_API = "https://api.atlassian.com/jsm/assets/workspace/{workspace_id}/v1"


class CMDBClient:
    def __init__(self, workspace_id: str, auth: AtlassianAuth) -> None:
        self._base = ASSETS_API.format(workspace_id=workspace_id)
        self._auth = auth

    async def _get(self, path: str, params: dict | None = None) -> Any:
        headers = await self._auth.headers()
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(f"{self._base}{path}", headers=headers, params=params or {})
            resp.raise_for_status()
            return resp.json()

    async def search_assets(self, aql: str, max_results: int = 25) -> list[dict]:
        """Search assets using AQL (Assets Query Language)."""
        log.info("cmdb.search_assets", aql=aql)
        data = await self._get("/object/aql", {"qlQuery": aql, "maxResults": min(max_results, 50)})
        return [_flatten_asset(obj) for obj in data.get("values", [])]

    async def get_asset(self, object_id: str) -> dict:
        log.info("cmdb.get_asset", id=object_id)
        data = await self._get(f"/object/{object_id}")
        asset = _flatten_asset(data)

        # Fetch linked objects
        refs = await self._get(f"/object/{object_id}/referenceobjects")
        asset["linked_assets"] = [
            {"id": r.get("id", ""), "label": r.get("label", ""), "type": r.get("objectType", {}).get("name", "")}
            for r in refs.get("values", [])
        ]
        return asset

    async def list_object_types(self) -> list[dict]:
        log.info("cmdb.list_object_types")
        data = await self._get("/objecttype/global")
        return [
            {"id": t.get("id", ""), "name": t.get("name", ""), "description": t.get("description", "")}
            for t in data.get("values", [])
        ]


def _flatten_asset(obj: dict) -> dict:
    attrs: dict[str, Any] = {}
    for a in obj.get("attributes", []):
        name = a.get("objectTypeAttribute", {}).get("name", "")
        values = [v.get("displayValue", v.get("value", "")) for v in a.get("objectAttributeValues", [])]
        if name and values:
            attrs[name] = values[0] if len(values) == 1 else values
    return {
        "id":         obj.get("id", ""),
        "label":      obj.get("label", ""),
        "type":       obj.get("objectType", {}).get("name", ""),
        "created":    obj.get("created", ""),
        "updated":    obj.get("updated", ""),
        "attributes": attrs,
    }
