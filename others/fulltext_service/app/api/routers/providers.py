"""List available fetcher providers, document parsers, and OCR engines."""

from __future__ import annotations

from fastapi import APIRouter

from app.fetchers import describe_fetchers
from app.models.schemas import FetcherRead, OcrEngineRead, ParserRead
from app.parsers import describe_parsers
from app.parsers.adapters.pdf.ocr import describe_ocr_engines

router = APIRouter(prefix="/providers", tags=["providers"])


@router.get("/fetchers", response_model=list[FetcherRead])
def list_fetchers() -> list[FetcherRead]:
    return [
        FetcherRead(
            key=key,
            content_type=info.get("content_type", ""),
            output_suffix=info.get("output_suffix", ""),
            description=info.get("description", ""),
            configured=info.get("configured", True),
        )
        for key, info in describe_fetchers().items()
    ]


@router.get("/parsers", response_model=list[ParserRead])
def list_parsers() -> list[ParserRead]:
    return [
        ParserRead(
            key=key,
            content_type=info.get("content_type", ""),
            suffixes=info.get("suffixes", ""),
            priority=info.get("priority", ""),
        )
        for key, info in describe_parsers().items()
    ]


@router.get("/ocr-engines", response_model=list[OcrEngineRead])
def list_ocr_engines() -> list[OcrEngineRead]:
    """Return live availability status for every supported OCR engine.

    Reflects the current Python environment – results change if you
    install/uninstall packages without restarting the server only after
    the next server restart (due to Python import caching).
    """
    return [OcrEngineRead(**engine) for engine in describe_ocr_engines()]
