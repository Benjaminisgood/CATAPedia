from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from .base import EngineConversionRequest, EngineConversionResult, PdfToMarkdownConverter, pick_markdown_file


class MonkeyOCRV15Converter(PdfToMarkdownConverter):
    name = "monkeyocr_v15"
    label = "MonkeyOCR v1.5"
    description = "State-of-the-art academic document parser; strongest paper-to-markdown quality in latest benchmarks."
    install_hint = (
        "git clone https://github.com/Yuliang-Liu/MonkeyOCR && set MONKEYOCR_ROOT, then run Python parse.py"
    )
    recommended_for_research = True

    def is_available(self) -> tuple[bool, str | None]:
        root = os.environ.get("MONKEYOCR_ROOT", "").strip()
        if not root:
            return False, self.install_hint
        parse_script = Path(root) / "parse.py"
        if not parse_script.exists():
            return False, self.install_hint
        if shutil.which("python3") is None:
            return False, "python3_not_found"
        return True, None

    def convert(self, request: EngineConversionRequest) -> EngineConversionResult:
        root = os.environ.get("MONKEYOCR_ROOT", "").strip()
        parse_script = Path(root) / "parse.py"
        if not parse_script.exists():
            raise RuntimeError("monkeyocr_parse_script_not_found")

        request.output_dir.mkdir(parents=True, exist_ok=True)
        command = [
            "python3",
            str(parse_script),
            str(request.pdf_path),
            "-o",
            str(request.output_dir),
        ]
        subprocess.run(command, check=True, capture_output=True, text=True, cwd=str(parse_script.parent))

        markdown_path = pick_markdown_file(request.output_dir)
        if markdown_path is None:
            raise RuntimeError("monkeyocr_completed_but_no_markdown_file_found")
        return EngineConversionResult(markdown_path=markdown_path)
