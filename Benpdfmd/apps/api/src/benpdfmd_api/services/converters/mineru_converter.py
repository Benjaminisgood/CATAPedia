from __future__ import annotations

import shutil
import subprocess

from .base import EngineConversionRequest, EngineConversionResult, PdfToMarkdownConverter, pick_markdown_file


class MinerUConverter(PdfToMarkdownConverter):
    name = "mineru"
    label = "MinerU 2.5 (magic-pdf)"
    description = "Research-paper-first parsing pipeline, default for academic PDF to markdown."
    install_hint = "python3 -m pip install magic-pdf"
    recommended_for_research = False

    def is_available(self) -> tuple[bool, str | None]:
        if shutil.which("mineru"):
            return True, None
        return False, self.install_hint

    def convert(self, request: EngineConversionRequest) -> EngineConversionResult:
        request.output_dir.mkdir(parents=True, exist_ok=True)
        command = ["mineru", "-p", str(request.pdf_path), "-o", str(request.output_dir)]
        subprocess.run(command, check=True, capture_output=True, text=True)
        markdown_path = pick_markdown_file(request.output_dir)
        if markdown_path is None:
            raise RuntimeError("mineru_completed_but_no_markdown_file_found")
        return EngineConversionResult(markdown_path=markdown_path)
