"""BigQuery connector using Application Default Credentials (WIF-compatible).

Config is read from app.config (GOOGLE_CLOUD_PROJECT, BIGQUERY_DATASET,
BIGQUERY_TABLE) so you only need to set those env vars — no code changes.

Run once to populate the table:
    python -m app.cli bootstrap-bigquery

Then this connector will read from that table on every seed.
"""

import logging
from datetime import date

from .base import SiloConnector
from .models import SourceDocument

logger = logging.getLogger(__name__)


class BigQueryConnector(SiloConnector):
    """Fetches SourceDocument rows from a BigQuery table via ADC / WIF."""

    source_type = "bigquery"

    def __init__(self, project: str, dataset: str, table: str):
        try:
            from google.cloud import bigquery
            from google.auth import default as google_auth_default

            credentials, _ = google_auth_default(
                scopes=["https://www.googleapis.com/auth/bigquery.readonly"]
            )
            self.client = bigquery.Client(project=project, credentials=credentials)
            self.table_ref = f"{project}.{dataset}.{table}"
            self._available = True
        except Exception as exc:
            logger.warning(
                "BigQueryConnector could not initialise (ADC not configured?): %s", exc
            )
            self._available = False
            self.table_ref = f"{project}.{dataset}.{table}"

    def fetch(self) -> list[SourceDocument]:
        if not self._available:
            logger.warning(
                "BigQuery not available — skipping silo %s", self.table_ref
            )
            return []

        query = f"""
            SELECT source_id, title, owner, classification,
                   allowed_groups, updated_at, body
            FROM `{self.table_ref}`
        """
        try:
            rows = self.client.query(query).result()
        except Exception as exc:
            raise ConnectionError(
                f"BigQuery fetch failed for {self.table_ref}: {exc}"
            ) from exc

        return [
            SourceDocument(
                source_id=r["source_id"],
                title=r["title"],
                source_type=self.source_type,
                owner=r["owner"],
                classification=r["classification"],
                allowed_groups=list(r["allowed_groups"]),
                updated_at=(
                    r["updated_at"]
                    if isinstance(r["updated_at"], date)
                    else date.fromisoformat(str(r["updated_at"]))
                ),
                body=r["body"],
            )
            for r in rows
        ]
