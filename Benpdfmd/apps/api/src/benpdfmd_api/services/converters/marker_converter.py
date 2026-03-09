from __future__ import annotations

import shutil
import subprocess

from .base import EngineConversionRequest, EngineConversionResult, PdfToMarkdownConverter, pick_markdown_file


class MarkerConverter(PdfToMarkdownConverter):
    name = "marker"
    label = "Marker"
    description = "High-quality OCR and layout-aware markdown conversion with marker-pdf."
    install_hint = "python3 -m pip install marker-pdf"

    def is_available(self) -> tuple[bool, str | None]:
        if shutil.which("marker_single"):
            return True, None
        return False, self.install_hint

    def convert(self, request: EngineConversionRequest) -> EngineConversionResult:
        request.output_dir.mkdir(parents=True, exist_ok=True)
        command = [
            "marker_single",
            str(request.pdf_path),
            str(request.output_dir),
            "--output_format",
            "markdown",
        ]
        if request.options.get("force_ocr"):
            command.append("--force_ocr")

        subprocess.run(command, check=True, capture_output=True, text=True)
        markdown_path = pick_markdown_file(request.output_dir)
        if markdown_path is None:
            raise RuntimeError("marker_completed_but_no_markdown_file_found")
        return EngineConversionResult(markdown_path=markdown_path)
