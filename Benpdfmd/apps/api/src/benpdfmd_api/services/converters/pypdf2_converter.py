from __future__ import annotations

from PyPDF2 import PdfReader

from .base import EngineConversionRequest, EngineConversionResult, PdfToMarkdownConverter


class PyPdfConverter(PdfToMarkdownConverter):
    name = "pypdf2"
    label = "PyPDF2 (Base)"
    description = "Pure Python baseline extraction, no external runtime needed."

    def is_available(self) -> tuple[bool, str | None]:
        return True, None

    def convert(self, request: EngineConversionRequest) -> EngineConversionResult:
        reader = PdfReader(str(request.pdf_path))
        sections: list[str] = []
        for index, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                sections.append(f"## Page {index}\n\n{text}")

        markdown = "\n\n".join(sections).strip()
        if not markdown:
            markdown = "_No extractable text found by pypdf2._"
        return EngineConversionResult(markdown_text=markdown)
