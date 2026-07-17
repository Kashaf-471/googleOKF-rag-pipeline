"""app/cli.py — admin commands: seed, bootstrap-bigquery, seed-local-db.

seed
----
1. Pre-seeds the SQLite local_db with the built-in synthetic corpus
   (so the app works immediately even without cloud credentials).
2. Registers all available silo connectors (local_db, BigQuery,
   API, Drive) via SiloRegistry.
3. Fetches every silo, redacts PII, and indexes into the vector store.

bootstrap-bigquery
------------------
Creates the BigQuery table and uploads synthetic audit records.

seed-local-db
-------------
(Re-)writes just the synthetic corpus into the local SQLite silo.
Useful for a quick reset without touching BigQuery.
"""

import argparse
import logging
import os
from datetime import datetime

from app.config import settings
from app.data import synthetic_documents
from app.pii import redact_text
from app.vectorstore import get_vectorstore
from app.models import Chunk

from silos.registry import SiloRegistry
from silos.local_db import LocalDBConnector
from silos.bigquery_connector import BigQueryConnector
from silos.api_connector import APIConnector
from silos.drive_connector import DriveConnector

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Default SQLite path — lives next to ChromaDB data
_LOCAL_DB_PATH = os.path.join(".data", "local_silo.db")


# ---------------------------------------------------------------------------
# Helper: build the registry from env / available credentials
# ---------------------------------------------------------------------------

def _build_registry() -> SiloRegistry:
    registry = SiloRegistry()

    # 1. Local SQLite — always available; pre-seeded with synthetic corpus
    registry.register(LocalDBConnector(_LOCAL_DB_PATH))

    # 2. BigQuery — only when GCP project + dataset/table are configured
    project = settings.google_cloud_project
    dataset = settings.bigquery_dataset
    table = settings.bigquery_table
    if project and dataset and table:
        registry.register(
            BigQueryConnector(project=project, dataset=dataset, table=table)
        )
    else:
        logger.info(
            "BigQuery silo skipped — GOOGLE_CLOUD_PROJECT / BIGQUERY_DATASET / "
            "BIGQUERY_TABLE not fully set."
        )

    # 3. External REST API — enabled via API_CONNECTOR_URL in .env
    if settings.api_connector_url:
        registry.register(
            APIConnector(
                base_url=settings.api_connector_url,
                auth_token=settings.api_connector_token,
            )
        )
    else:
        logger.info("API silo skipped — API_CONNECTOR_URL not set.")

    # 4. Google Drive — enabled via DRIVE_FOLDER_ID in .env + client_secret.json
    if settings.drive_folder_id:
        registry.register(DriveConnector(folder_id=settings.drive_folder_id))
    else:
        logger.info("Drive silo skipped — DRIVE_FOLDER_ID not set.")

    return registry


# ---------------------------------------------------------------------------
# Command: seed-local-db
# ---------------------------------------------------------------------------

def seed_local_db() -> None:
    """Writes synthetic corpus into the local SQLite silo."""
    logger.info("Seeding local SQLite silo with synthetic corpus…")
    os.makedirs(".data", exist_ok=True)
    connector = LocalDBConnector(_LOCAL_DB_PATH)
    for doc in synthetic_documents():
        # Exclude bigquery documents so they are fetched exclusively from the BigQuery silo
        if doc.source_type != "bigquery":
            connector.upsert(doc)
    logger.info("Local SQLite silo ready at %s", _LOCAL_DB_PATH)


# ---------------------------------------------------------------------------
# Command: seed
# ---------------------------------------------------------------------------

def seed() -> None:
    """Seeds the vector store with documents from all real silos."""

    # Step 1 — ensure the local SQLite silo is populated
    seed_local_db()

    # Step 2 — fetch from every registered silo
    registry = _build_registry()
    logger.info("Fetching documents from all registered silos…")
    try:
        docs = registry.fetch_all()
    except ConnectionError as exc:
        logger.error("Silo fetch error: %s", exc)
        raise

    logger.info("Total documents fetched across all silos: %d", len(docs))

    # Deduplicate by source_id — keep the first occurrence (local_db wins over BQ
    # for records that exist in both, e.g. AUD-2026-04 seeded into both silos).
    seen: set[str] = set()
    unique_docs = []
    for doc in docs:
        if doc.source_id not in seen:
            seen.add(doc.source_id)
            unique_docs.append(doc)
        else:
            logger.warning(
                "Duplicate source_id '%s' from silo [%s] — skipping.",
                doc.source_id, doc.source_type,
            )
    logger.info(
        "Unique documents after deduplication: %d (dropped %d duplicate(s)).",
        len(unique_docs), len(docs) - len(unique_docs),
    )
    docs = unique_docs

    # Step 3 — clear the vector store and re-index
    vectorstore = get_vectorstore()
    logger.info("Clearing existing vector store…")
    vectorstore.clear()

    chunks: list[Chunk] = []
    for doc in docs:
        logger.info("Processing [%s] %s", doc.source_type, doc.source_id)
        redacted_text, version = redact_text(doc.body)
        chunk_id = f"{doc.source_id}-chunk-1"
        metadata = {
            "source_id": doc.source_id,
            "title": doc.title,
            "source_type": doc.source_type,
            "owner": doc.owner,
            "classification": doc.classification,
            "allowed_groups": doc.allowed_groups,
            "updated_at": doc.updated_at.isoformat(),
            "redaction_version": version,
        }
        chunks.append(Chunk(chunk_id=chunk_id, text=redacted_text, metadata=metadata))

    logger.info(
        "Adding %d chunks to [%s] vector store…", len(chunks), settings.vector_backend
    )
    vectorstore.add_chunks(chunks)
    logger.info("Seeding complete.")


# ---------------------------------------------------------------------------
# Command: bootstrap-bigquery
# ---------------------------------------------------------------------------

def bootstrap_bigquery() -> None:
    """Creates and populates the BigQuery table for demonstration."""
    if not settings.google_cloud_project:
        logger.error("GOOGLE_CLOUD_PROJECT must be set to bootstrap BigQuery.")
        return

    try:
        from google.cloud import bigquery

        client = bigquery.Client(project=settings.google_cloud_project)

        dataset_id = f"{settings.google_cloud_project}.{settings.bigquery_dataset}"
        dataset = bigquery.Dataset(dataset_id)
        dataset.location = settings.google_cloud_location
        try:
            client.create_dataset(dataset, exists_ok=True)
            logger.info("Dataset %s ready.", settings.bigquery_dataset)
        except Exception as exc:
            logger.warning("Dataset creation note: %s", exc)

        table_id = f"{dataset_id}.{settings.bigquery_table}"

        schema = [
            bigquery.SchemaField("source_id",       "STRING", mode="REQUIRED"),
            bigquery.SchemaField("title",            "STRING", mode="REQUIRED"),
            bigquery.SchemaField("body",             "STRING", mode="REQUIRED"),
            bigquery.SchemaField("owner",            "STRING", mode="REQUIRED"),
            bigquery.SchemaField("classification",   "STRING", mode="REQUIRED"),
            bigquery.SchemaField("allowed_groups",   "STRING", mode="REPEATED"),
            bigquery.SchemaField("updated_at",       "DATE",   mode="REQUIRED"),
        ]

        table = bigquery.Table(table_id, schema=schema)
        try:
            client.delete_table(table_id, not_found_ok=True)
            table = client.create_table(table)
            logger.info("Table %s created.", table.table_id)
        except Exception as exc:
            logger.error("Failed to create table: %s", exc)
            return

        # Upload only the BigQuery-typed docs from the synthetic corpus
        bq_docs = [d for d in synthetic_documents() if d.source_type == "bigquery"]
        if not bq_docs:
            logger.info("No BigQuery documents found in synthetic data.")
            return

        rows = [
            {
                "source_id":     d.source_id,
                "title":         d.title,
                "body":          d.body,
                "owner":         d.owner,
                "classification": d.classification,
                "allowed_groups": d.allowed_groups,
                "updated_at":    d.updated_at.isoformat(),
            }
            for d in bq_docs
        ]

        errors = client.insert_rows_json(table, rows)
        if errors:
            logger.error("Errors inserting rows: %s", errors)
        else:
            logger.info(
                "Successfully inserted %d rows into %s", len(rows), table_id
            )

    except Exception as exc:
        logger.error("BigQuery bootstrap failed: %s", exc)


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Admin CLI for Policy Copilot")
    parser.add_argument(
        "command",
        choices=["seed", "seed-local-db", "bootstrap-bigquery"],
        help="Command to run",
    )
    args = parser.parse_args()

    if args.command == "seed":
        seed()
    elif args.command == "seed-local-db":
        seed_local_db()
    elif args.command == "bootstrap-bigquery":
        bootstrap_bigquery()
