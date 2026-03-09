from __future__ import annotations

import importlib

from .base import EngineConversionRequest, EngineConversionResult, PdfToMarkdownConverter


class PyMuPdf4LLMConverter(PdfToMarkdownConverter):
    name = "pymupdf4llm"
    label = "PyMuPDF4LLM"
    description = "Structured PDF extraction with strong local text layout recovery."
    install_hint = "python3 -m pip install pymupdf4llm"

    def is_available(self) -> tuple[bool, str | None]:
        try:
            importlib.import_module("pymupdf4llm")
            return True, None
        except Exception:
            return False, self.install_hint

    def convert(self, request: EngineConversionRequest) -> EngineConversionResult:
        pymupdf4llm = importlib.import_module("pymupdf4llm")
        markdown = pymupdf4llm.to_markdown(str(request.pdf_path))
        if not isinstance(markdown, str):
            markdown = str(markdown)
        return EngineConversionResult(markdown_text=markdown)
