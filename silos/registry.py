"""silos/registry.py — dispatches fetch across all registered connectors."""

import logging
from .base import SiloConnector
from .models import SourceDocument

logger = logging.getLogger(__name__)


class SiloRegistry:
    """Holds one connector per source_type and fetches from all of them."""

    def __init__(self):
        self._connectors: dict[str, SiloConnector] = {}

    def register(self, connector: SiloConnector) -> "SiloRegistry":
        """Register a connector.  Returns self for fluent chaining."""
        self._connectors[connector.source_type] = connector
        logger.info("Registered silo connector: %s", connector.source_type)
        return self

    def fetch_all(self) -> list[SourceDocument]:
        """Fetches every registered silo.

        Logs and skips silos that raise ConnectionError so a single
        unavailable silo (e.g. BigQuery not bootstrapped yet) does not
        abort the entire seed.
        """
        docs: list[SourceDocument] = []
        for source_type, connector in self._connectors.items():
            try:
                fetched = connector.fetch()
                logger.info(
                    "Silo [%s] returned %d document(s).", source_type, len(fetched)
                )
                docs.extend(fetched)
            except ConnectionError as exc:
                logger.warning(
                    "Silo [%s] unavailable — skipping. Reason: %s", source_type, exc
                )
        return docs
