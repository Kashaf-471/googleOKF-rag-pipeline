"""Generic REST API silo connector.

Expects the remote endpoint to expose GET /documents returning a JSON
array of objects that map 1-to-1 with SourceDocument fields.
"""

from datetime import date

import requests

from .base import SiloConnector
from .models import SourceDocument


class APIConnector(SiloConnector):
    """Pulls documents from a REST endpoint returning JSON."""

    source_type = "api"

    def __init__(
        self,
        base_url: str,
        auth_token: str | None = None,
        timeout: int = 10,
    ):
        self.base_url = base_url.rstrip("/")
        self.auth_token = auth_token
        self.timeout = timeout

    def fetch(self) -> list[SourceDocument]:
        headers = (
            {"Authorization": f"Bearer {self.auth_token}"} if self.auth_token else {}
        )
        try:
            resp = requests.get(
                f"{self.base_url}/documents",
                headers=headers,
                timeout=self.timeout,
            )
            resp.raise_for_status()
        except requests.exceptions.RequestException as exc:
            raise ConnectionError(
                f"API fetch failed for {self.base_url}: {exc}"
            ) from exc

        payload = resp.json()
        return [
            SourceDocument(
                source_id=item["source_id"],
                title=item["title"],
                source_type=self.source_type,
                owner=item["owner"],
                classification=item["classification"],
                allowed_groups=item["allowed_groups"],
                updated_at=date.fromisoformat(item["updated_at"]),
                body=item["body"],
            )
            for item in payload
        ]
