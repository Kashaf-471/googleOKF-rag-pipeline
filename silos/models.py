"""Shared schema every connector maps into.

Reuses the Pydantic SourceDocument already defined in app.models so there
is a single source of truth.  Import from here inside the silos package.
"""
from app.models import SourceDocument  # noqa: F401 – re-export

__all__ = ["SourceDocument"]
