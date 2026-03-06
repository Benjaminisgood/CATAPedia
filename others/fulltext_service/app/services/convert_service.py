"""Core conversion logic: full-text file (XML/HTML/PDF) → JSON/Markdown blocks."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable, Iterable, List, Optional

from app.core.config import settings
from app.parsers import build_blocks, resolve_parser
from app.parsers.models import DocumentBlock, StructuredDocument

LOGGER = logging.getLogger(__name__)


def _render_markdown(document: StructuredDocument) -> str:
    """Render a StructuredDocument as a Markdown string with YAML front matter."""
    meta = document.metadata.to_dict()
    authors = meta.get("author_list") or []
    author_text = "; ".join(str(a) for a in authors if str(a).strip()) if isinstance(authors, list) else str(authors)

    lines = [
        "---",
        f"title: {meta.get('title') or ''}",
        f"doi: {meta.get('doi') or ''}",
        f"journal: {meta.get('journal') or ''}",
        f"date: {meta.get('date') or ''}",
        f"authors: {author_text}",
        "---",
        "",
    ]

    title = (meta.get("title") or "").strip()
    title_written = False
    if title:
        lines.append(f"# {title}")
        lines.append("")
        title_written = True

    meta_lines: list[str] = []
    for key, label in [("doi", "DOI"), ("journal", "Journal"), ("date", "Date")]:
        if meta.get(key):
            meta_lines.append(f"- {label}: {meta[key]}")
    if author_text:
        meta_lines.append(f"- Authors: {author_text}")
    if meta_lines:
        lines.extend(meta_lines)
        lines.append("")

    for block in document.blocks:
        heading_level = _block_heading_level(block)
        if heading_level and block.type == "text":
            heading_text = (block.content or "").strip()
            if not heading_text:
                continue
            if title_written and heading_level == 1 and title and heading_text.casefold() == title.casefold():
                continue
            lines.append(f"{'#' * heading_level} {heading_text}")
            lines.append("")
            continue

        if block.type == "text":
            text = (block.content or "").strip()
            if text:
                lines.append(text)
                lines.append("")
            continue

        if block.type == "table":
            table_lines = _render_table_markdown(block)
            if table_lines:
                lines.extend(table_lines)
                lines.append("")
            continue

        if block.type == "figure":
            figure_lines = _render_figure_markdown(block)
            if figure_lines:
                lines.extend(figure_lines)
                lines.append("")
            continue

        text = (block.content or "").strip()
        if text:
            lines.append(text)
            lines.append("")

    return "\n".join(lines).strip() + "\n"


def _block_heading_level(block: DocumentBlock) -> Optional[int]:
    metadata = getattr(block, "metadata", {}) or {}
    raw_level = metadata.get("heading_level")
    if isinstance(raw_level, str) and raw_level.isdigit():
        raw_level = int(raw_level)
    if isinstance(raw_level, int):
        return max(1, min(raw_level, 6))
    role = str(metadata.get("role") or "").lower()
    if role in {"heading", "title", "section_title"}:
        return 2
    return None


def _render_table_markdown(block: DocumentBlock) -> list[str]:
    table = block.table or {}
    lines: list[str] = []
    caption = (table.get("caption") or "").strip()
    if caption:
        lines.append(f"**Table:** {caption}")
    header = [str(cell).strip() for cell in (table.get("header") or []) if cell is not None]
    rows = table.get("rows") or []
    if header:
        columns = len(header)
        lines.append("| " + " | ".join(header) + " |")
        lines.append("| " + " | ".join(["---"] * columns) + " |")
        for row in rows:
            padded = [str(cell).strip() for cell in row] + [""] * max(0, columns - len(row))
            lines.append("| " + " | ".join(padded[:columns]) + " |")
        return lines
    if rows:
        for row in rows:
            values = [str(cell).strip() for cell in row if cell is not None]
            if values:
                lines.append(" | ".join(values))
        return lines
    fallback = (block.content or "").strip()
    if fallback:
        lines.append(fallback)
    return lines


def _render_figure_markdown(block: DocumentBlock) -> list[str]:
    figure = block.figure or {}
    caption = (figure.get("caption") or "").strip()
    label = (figure.get("label") or "").strip()
    if label and caption and not caption.startswith(label):
        caption = f"{label}: {caption}"
    caption = caption or (block.content or "").strip()
    if not caption:
        return []
    return [f"*Figure:* {caption}"]


def parse_document(
    source_path: Path,
    parser_name: Optional[str] = None,
    *,
    embed_base64: bool = True,
) -> StructuredDocument:
    """Parse a single full-text file into a StructuredDocument."""
    raw_text = source_path.read_text(encoding="utf-8", errors="ignore")
    parser_cls = resolve_parser(source_path, name=parser_name, raw_text=raw_text)
    soup = parser_cls.open_file(str(source_path))
    metadata = parser_cls.get_metadata(soup)
    paragraphs = parser_cls.parsing(soup)
    blocks = build_blocks(paragraphs, source_path=source_path, embed_base64=embed_base64)
    return StructuredDocument(metadata=metadata, blocks=blocks)


def convert_file(
    source_path: Path,
    output_dir: Path,
    parser_name: Optional[str] = None,
    output_format: str = "json",
) -> List[Path]:
    """Convert a single file to JSON and/or Markdown.

    Returns a list of output file paths.
    """
    fmt = (output_format or "json").lower()
    embed_base64 = settings.embed_table_figure_base64 and fmt in {"json", "both"}
    document = parse_document(source_path, parser_name, embed_base64=embed_base64)
    output_dir.mkdir(parents=True, exist_ok=True)
    outputs: List[Path] = []

    if fmt in {"json", "both"}:
        output_path = output_dir / f"{source_path.stem}.json"
        document.to_json(output_path)
        outputs.append(output_path)

    if fmt in {"md", "markdown", "both"}:
        output_path = output_dir / f"{source_path.stem}.md"
        output_path.write_text(_render_markdown(document), encoding="utf-8")
        outputs.append(output_path)

    return outputs


def _supported_suffixes() -> set[str]:
    from app.parsers import describe_parsers
    suffixes: set[str] = set()
    for meta in describe_parsers().values():
        for suffix in (meta.get("suffixes") or "").split(","):
            suffix = suffix.strip()
            if suffix:
                if not suffix.startswith("."):
                    suffix = f".{suffix}"
                suffixes.add(suffix.lower())
    return suffixes or {".xml"}


def iter_source_files(path: Path) -> Iterable[Path]:
    suffixes = _supported_suffixes()
    if path.is_file():
        if path.suffix.lower() in suffixes:
            yield path
        return
    for suffix in suffixes:
        for file_path in sorted(path.rglob(f"*{suffix}")):
            if file_path.is_file():
                yield file_path


def convert_path(
    input_path: Path,
    output_dir: Path,
    *,
    parser_name: Optional[str] = None,
    output_format: str = "json",
    log_cb: Optional[Callable[[str], None]] = None,
) -> List[Path]:
    """Convert all supported files in *input_path* (file or directory).

    Returns list of all output file paths.
    """
    def _log(msg: str) -> None:
        LOGGER.info(msg)
        if log_cb:
            log_cb(msg)

    source_files = list(iter_source_files(input_path))
    if not source_files:
        raise FileNotFoundError(f"未找到可转换的文件：{input_path}")

    _log(f"开始转换 {len(source_files)} 个文件")
    all_outputs: List[Path] = []
    for source_file in source_files:
        try:
            outputs = convert_file(source_file, output_dir, parser_name, output_format)
            all_outputs.extend(outputs)
            for out in outputs:
                _log(f"转换成功：{source_file.name} -> {out.name}")
        except Exception as exc:  # noqa: BLE001
            _log(f"转换失败：{source_file.name} | {exc}")

    _log(f"转换完成，输出目录：{output_dir.resolve()}")
    return all_outputs
