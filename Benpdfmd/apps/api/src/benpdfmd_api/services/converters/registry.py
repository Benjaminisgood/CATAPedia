from __future__ import annotations

from functools import lru_cache

from benpdfmd_api.schemas.converter import ConverterDescriptor

from .base import PdfToMarkdownConverter
from .marker_converter import MarkerConverter
from .mineru_converter import MinerUConverter
from .monkeyocr_converter import MonkeyOCRV15Converter
from .pymupdf4llm_converter import PyMuPdf4LLMConverter
from .pypdf2_converter import PyPdfConverter


class ConverterRegistry:
    def __init__(self) -> None:
        converters: list[PdfToMarkdownConverter] = [
            MonkeyOCRV15Converter(),
            MinerUConverter(),
            MarkerConverter(),
            PyMuPdf4LLMConverter(),
            PyPdfConverter(),
        ]
        self._converters = {item.name: item for item in converters}

    def get(self, name: str) -> PdfToMarkdownConverter | None:
        return self._converters.get(name)

    def list_descriptors(self) -> list[ConverterDescriptor]:
        items: list[ConverterDescriptor] = []
        for converter in self._converters.values():
            available, install_hint = converter.is_available()
            items.append(
                ConverterDescriptor(
                    name=converter.name,
                    label=converter.label,
                    description=converter.description,
                    is_available=available,
                    install_hint=install_hint,
                    recommended_for_research=converter.recommended_for_research,
                )
            )
        return items

    def resolve_default(self) -> str:
        for key in ("monkeyocr_v15", "mineru"):
            preferred = self._converters.get(key)
            if preferred:
                available, _ = preferred.is_available()
                if available:
                    return preferred.name

        for converter in self._converters.values():
            available, _ = converter.is_available()
            if available:
                return converter.name

        return "pypdf2"


@lru_cache
def get_converter_registry() -> ConverterRegistry:
    return ConverterRegistry()
