"""Document transformation toolkit with pluggable adapters."""

from __future__ import annotations

from app.parsers.block_builder import build_blocks
from app.parsers.models import DocumentBlock, Metadata, Paragraph, StructuredDocument
from app.parsers.base import BaseParser
from app.parsers.registry import (
    available_parsers,
    describe_parsers,
    register_parser,
    resolve_parser,
)

# Trigger adapter self-registration
from app.parsers.adapters import __all__ as _ADAPTERS  # noqa: F401

__all__ = [
    "BaseParser",
    "build_blocks",
    "StructuredDocument",
    "DocumentBlock",
    "Metadata",
    "Paragraph",
    "available_parsers",
    "describe_parsers",
    "register_parser",
    "resolve_parser",
]
