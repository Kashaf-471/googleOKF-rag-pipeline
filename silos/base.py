"""Abstract connector interface."""

from abc import ABC, abstractmethod
from .models import SourceDocument


class SiloConnector(ABC):
    """Base interface every silo connector must implement."""

    source_type: str

    @abstractmethod
    def fetch(self) -> list[SourceDocument]:
        """Pulls documents from the underlying silo.

        Returns:
            Documents in the shared SourceDocument schema.
        Raises:
            ConnectionError: If the underlying silo is unreachable.
        """
        raise NotImplementedError
