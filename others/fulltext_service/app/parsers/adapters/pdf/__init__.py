"""PDF-based adapters."""

from __future__ import annotations

from . import ocr  # noqa: F401 – registers WileyPDFParser
from . import generic  # noqa: F401 – registers GenericPDFParser

__all__ = ["ocr", "generic"]
