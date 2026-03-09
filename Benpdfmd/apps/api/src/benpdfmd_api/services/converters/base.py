from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class EngineConversionRequest:
    pdf_path: Path
    output_dir: Path
    options: dict[str, Any]


@dataclass(frozen=True)
class EngineConversionResult:
    markdown_text: str | None = None
    markdown_path: Path | None = None


class PdfToMarkdownConverter(ABC):
    name: str
    label: str
    description: str
    install_hint: str | None = None
    recommended_for_research: bool = False

    @abstractmethod
    def is_available(self) -> tuple[bool, str | None]:
        pass

    @abstractmethod
    def convert(self, request: EngineConversionRequest) -> EngineConversionResult:
        pass


def pick_markdown_file(output_dir: Path) -> Path | None:
    if not output_dir.exists():
        return None
    markdown_files = sorted(output_dir.rglob("*.md"))
    if not markdown_files:
        return None
    # Prefer the largest markdown file; tool output folders may contain tiny helper md files.
    return max(markdown_files, key=lambda item: item.stat().st_size)
