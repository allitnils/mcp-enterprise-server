"""Unit tests for Jira client — uses respx to mock HTTP."""
import pytest
import respx
import httpx
import json

from mcp_enterprise.resources.jira import JiraClient, _adf_to_text
from mcp_enterprise.auth import AtlassianAuth


class MockAuth(AtlassianAuth):
    def __init__(self):
        pass

    async def headers(self):
        return {"Authorization": "Bearer test-token", "Accept": "application/json"}


BASE = "https://test.atlassian.net"


def make_client():
    return JiraClient(BASE, MockAuth())


@pytest.mark.asyncio
async def test_search_issues_returns_flattened():
    payload = {
        "issues": [{
            "key": "INFRA-1",
            "fields": {
                "summary": "Test issue",
                "status": {"name": "Open"},
                "issuetype": {"name": "Bug"},
                "priority": {"name": "High"},
                "assignee": {"displayName": "Alice"},
                "reporter": {"displayName": "Bob"},
                "labels": ["infra", "urgent"],
                "created": "2026-01-01T00:00:00.000Z",
                "updated": "2026-01-02T00:00:00.000Z",
            }
        }]
    }
    with respx.mock:
        respx.get(f"{BASE}/rest/api/3/search").mock(return_value=httpx.Response(200, json=payload))
        client = make_client()
        results = await client.search_issues("project = INFRA")

    assert len(results) == 1
    assert results[0]["key"] == "INFRA-1"
    assert results[0]["status"] == "Open"
    assert results[0]["assignee"] == "Alice"
    assert "infra" in results[0]["labels"]


@pytest.mark.asyncio
async def test_list_projects():
    payload = {"values": [{"key": "INFRA", "name": "Infrastructure", "projectTypeKey": "software"}]}
    with respx.mock:
        respx.get(f"{BASE}/rest/api/3/project/search").mock(return_value=httpx.Response(200, json=payload))
        client = make_client()
        projects = await client.list_projects()

    assert projects[0]["key"] == "INFRA"
    assert projects[0]["name"] == "Infrastructure"


def test_adf_to_text_simple():
    node = {
        "type": "doc",
        "content": [
            {"type": "paragraph", "content": [
                {"type": "text", "text": "Hello"},
                {"type": "text", "text": "world"},
            ]}
        ]
    }
    result = _adf_to_text(node)
    assert "Hello" in result
    assert "world" in result


def test_adf_to_text_empty():
    assert _adf_to_text(None) == ""
    assert _adf_to_text({}) == ""
