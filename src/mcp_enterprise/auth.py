"""OAuth 2.0 client-credentials token manager with auto-refresh."""
import time
from dataclasses import dataclass, field

import httpx
import structlog

log = structlog.get_logger()


@dataclass
class TokenCache:
    access_token: str = ""
    expires_at: float = 0.0

    def is_valid(self, buffer_seconds: int = 60) -> bool:
        return bool(self.access_token) and time.monotonic() < self.expires_at - buffer_seconds


class AtlassianAuth:
    """Manages OAuth 2.0 client-credentials tokens for Atlassian Cloud APIs."""

    TOKEN_URL = "https://auth.atlassian.com/oauth/token"

    def __init__(self, client_id: str, client_secret: str, scopes: list[str]) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._scopes = scopes
        self._cache = TokenCache()

    async def get_token(self) -> str:
        if self._cache.is_valid():
            return self._cache.access_token

        log.info("Refreshing Atlassian OAuth token")
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                self.TOKEN_URL,
                json={
                    "grant_type": "client_credentials",
                    "client_id": self._client_id,
                    "client_secret": self._client_secret,
                    "audience": "api.atlassian.com",
                    "scope": " ".join(self._scopes),
                },
            )
            resp.raise_for_status()
            data = resp.json()

        self._cache.access_token = data["access_token"]
        self._cache.expires_at = time.monotonic() + data.get("expires_in", 3600)
        log.info("Token refreshed", expires_in=data.get("expires_in"))
        return self._cache.access_token

    async def headers(self) -> dict[str, str]:
        token = await self.get_token()
        return {"Authorization": f"Bearer {token}", "Accept": "application/json"}
