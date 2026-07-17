"""Real SQLite-backed silo.  Runs with zero external setup.

The CLI pre-seeds this database from the existing synthetic corpus so
the app works offline immediately.  Additional rows can be inserted via
LocalDBConnector.upsert() at any time.
"""

import json
import sqlite3
from datetime import date

from .base import SiloConnector
from .models import SourceDocument


class LocalDBConnector(SiloConnector):
    """Reads/writes a local SQLite database file."""

    source_type = "local_db"

    def __init__(self, db_path: str = ".data/local_silo.db"):
        self.db_path = db_path
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        conn = sqlite3.connect(self.db_path)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS documents (
                source_id    TEXT PRIMARY KEY,
                title        TEXT NOT NULL,
                owner        TEXT NOT NULL,
                classification TEXT NOT NULL,
                allowed_groups TEXT NOT NULL,
                updated_at   TEXT NOT NULL,
                body         TEXT NOT NULL
            )
        """)
        conn.commit()
        conn.close()

    def upsert(self, doc: SourceDocument) -> None:
        """Writes one document into the local silo."""
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            """INSERT OR REPLACE INTO documents
               (source_id, title, owner, classification,
                allowed_groups, updated_at, body)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                doc.source_id,
                doc.title,
                doc.owner,
                doc.classification,
                json.dumps(doc.allowed_groups),
                doc.updated_at.isoformat(),
                doc.body,
            ),
        )
        conn.commit()
        conn.close()

    def fetch(self) -> list[SourceDocument]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM documents").fetchall()
        conn.close()

        return [
            SourceDocument(
                source_id=r["source_id"],
                title=r["title"],
                source_type=self.source_type,
                owner=r["owner"],
                classification=r["classification"],
                allowed_groups=json.loads(r["allowed_groups"]),
                updated_at=date.fromisoformat(r["updated_at"]),
                body=r["body"],
            )
            for r in rows
        ]
