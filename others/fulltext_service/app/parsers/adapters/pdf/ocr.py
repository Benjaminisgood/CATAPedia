"""OCR-based parser for PDF articles."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from app.core.config import settings
from app.parsers.models import Metadata, Paragraph
from app.parsers.base import BaseParser
from app.parsers.registry import register_parser
from app.parsers.text_cleaning import clean_text
from app.parsers.adapters.pdf.common import (
    chunk_text,
    classify_paragraph,
    guess_authors,
    guess_date,
    guess_doi,
    guess_journal,
    guess_title,
)

LOGGER = logging.getLogger(__name__)

try:
    from pdf2image import convert_from_path  # type: ignore
except ImportError:
    convert_from_path = None

try:
    import pytesseract  # type: ignore
except ImportError:
    pytesseract = None

try:
    from paddleocr import PaddleOCR  # type: ignore
except ImportError:
    PaddleOCR = None

try:
    import easyocr  # type: ignore
except ImportError:
    easyocr = None

try:
    from rapidocr_onnxruntime import RapidOCR  # type: ignore
except ImportError:
    RapidOCR = None

try:
    import numpy as np  # type: ignore
except ImportError:
    np = None

try:
    from PIL import ImageFilter  # type: ignore
except ImportError:
    ImageFilter = None

try:
    from PyPDF2 import PdfReader  # type: ignore
except ImportError:
    PdfReader = None


@dataclass(slots=True)
class OCRPage:
    number: int
    text: str


@dataclass(slots=True)
class OCRDocument:
    path: Path
    pages: List[OCRPage]
    raw_metadata: Dict[str, str]

    @property
    def full_text(self) -> str:
        return "\n".join(page.text for page in self.pages)


def ocr(
    pdf_path: str | Path,
    *,
    engine: Optional[str] = None,
    lang: Optional[str] = None,
    dpi: Optional[int] = None,
    preprocess: Optional[str] = None,
    tesseract_config: Optional[str] = None,
    easyocr_langs: Optional[Sequence[str] | str] = None,
    easyocr_gpu: Optional[bool] = None,
    paddle_lang: Optional[str] = None,
    paddle_use_angle_cls: Optional[bool] = None,
    paddle_use_gpu: Optional[bool] = None,
) -> OCRDocument:
    path = Path(pdf_path)
    if not path.is_file():
        raise FileNotFoundError(f"未找到 PDF 文件：{path}")

    options = _resolve_ocr_options(
        engine=engine,
        lang=lang,
        dpi=dpi,
        preprocess=preprocess,
        tesseract_config=tesseract_config,
        easyocr_langs=easyocr_langs,
        easyocr_gpu=easyocr_gpu,
        paddle_lang=paddle_lang,
        paddle_use_angle_cls=paddle_use_angle_cls,
        paddle_use_gpu=paddle_use_gpu,
    )
    resolved_engine = options["engine"]
    pages: List[OCRPage] = []

    if resolved_engine == "paddle":
        pages = _ocr_with_paddle(path, options)
    elif resolved_engine == "easyocr":
        pages = _ocr_with_easyocr(path, options)
    elif resolved_engine == "rapidocr":
        pages = _ocr_with_rapidocr(path, options)
    elif resolved_engine == "tesseract":
        pages = _ocr_with_tesseract(path, options)
    elif resolved_engine == "pypdf2":
        pages = _ocr_with_pypdf2(path)
    elif resolved_engine == "auto":
        pages = _ocr_auto(path, options)
    else:
        raise RuntimeError(f"未知 OCR 引擎：{resolved_engine}")

    raw_metadata = _read_pdf_metadata(path)
    return OCRDocument(path=path, pages=pages, raw_metadata=raw_metadata)


def _resolve_ocr_options(
    *,
    engine: Optional[str],
    lang: Optional[str],
    dpi: Optional[int],
    preprocess: Optional[str],
    tesseract_config: Optional[str],
    easyocr_langs,
    easyocr_gpu: Optional[bool],
    paddle_lang: Optional[str],
    paddle_use_angle_cls: Optional[bool],
    paddle_use_gpu: Optional[bool],
) -> Dict[str, object]:
    resolved_engine = (engine or settings.ocr_engine or "auto").lower().strip() or "auto"
    resolved_preprocess = (preprocess or settings.ocr_preprocess or "none").lower().strip() or "none"
    resolved_lang = lang or settings.ocr_lang
    resolved_dpi = dpi if dpi is not None else settings.ocr_dpi
    resolved_tesseract_config = tesseract_config or settings.ocr_tesseract_config or ""

    if easyocr_langs is None:
        easyocr_langs_list = list(settings.ocr_easyocr_langs or ["en"])
    elif isinstance(easyocr_langs, (list, tuple)):
        easyocr_langs_list = [str(item).strip() for item in easyocr_langs if str(item).strip()]
    else:
        easyocr_langs_list = [item.strip() for item in str(easyocr_langs).split(",") if item.strip()]

    if easyocr_gpu is None:
        easyocr_gpu = settings.ocr_easyocr_gpu
    resolved_easyocr_gpu = bool(easyocr_gpu) if easyocr_langs_list else False

    resolved_paddle_lang = paddle_lang or settings.ocr_paddle_lang
    resolved_paddle_angle_cls = (
        paddle_use_angle_cls if paddle_use_angle_cls is not None else settings.ocr_paddle_use_angle_cls
    )
    resolved_paddle_gpu = (
        paddle_use_gpu if paddle_use_gpu is not None else settings.ocr_paddle_use_gpu
    )

    return {
        "engine": resolved_engine,
        "lang": resolved_lang,
        "dpi": resolved_dpi,
        "preprocess": resolved_preprocess,
        "tesseract_config": resolved_tesseract_config,
        "easyocr_langs": easyocr_langs_list,
        "easyocr_gpu": resolved_easyocr_gpu,
        "paddle_lang": resolved_paddle_lang,
        "paddle_use_angle_cls": resolved_paddle_angle_cls,
        "paddle_use_gpu": resolved_paddle_gpu,
        "priority": [str(item).lower() for item in (settings.ocr_engine_priority or [])],
    }


def _preprocess_image(image, mode: str):
    if mode == "none":
        return image
    try:
        if mode == "grayscale":
            return image.convert("L")
        if mode == "binarize":
            gray = image.convert("L")
            return gray.point(lambda x: 0 if x < 180 else 255, "1")
        if mode == "sharpen" and ImageFilter is not None:
            return image.filter(ImageFilter.SHARPEN)
    except Exception:  # noqa: BLE001
        return image
    return image


def _images_from_pdf(path: Path, dpi: int):
    if not convert_from_path:
        raise RuntimeError("缺少 pdf2image，无法将 PDF 转为图片。")
    return convert_from_path(str(path), dpi=dpi)


def _ocr_with_tesseract(path: Path, options: Dict) -> List[OCRPage]:
    if not convert_from_path or not pytesseract:
        raise RuntimeError("缺少 pdf2image 或 pytesseract。")
    lang = str(options["lang"])
    dpi = int(options["dpi"])
    tesseract_config = str(options.get("tesseract_config") or "")
    preprocess = str(options.get("preprocess") or "none")
    LOGGER.info("OCR(Tesseract): %s dpi=%s lang=%s", path.name, dpi, lang)
    images = _images_from_pdf(path, dpi)
    return [
        OCRPage(
            number=idx,
            text=pytesseract.image_to_string(
                _preprocess_image(image, preprocess), lang=lang, config=tesseract_config or None
            ) or "",
        )
        for idx, image in enumerate(images, start=1)
    ]


def _easyocr_extract_text(result) -> str:
    lines: List[str] = []
    if not result:
        return ""
    for item in result:
        if item and len(item) >= 2:
            text = str(item[1]).strip()
            if text:
                lines.append(text)
    return "\n".join(lines)


def _ocr_with_easyocr(path: Path, options: Dict) -> List[OCRPage]:
    if not convert_from_path or not easyocr or np is None:
        raise RuntimeError("缺少 easyocr/pdf2image/numpy。")
    langs = options.get("easyocr_langs") or ["en"]
    dpi = int(options["dpi"])
    preprocess = str(options.get("preprocess") or "none")
    use_gpu = bool(options.get("easyocr_gpu"))
    reader = easyocr.Reader(list(langs), gpu=use_gpu)
    images = _images_from_pdf(path, dpi)
    return [
        OCRPage(
            number=idx,
            text=_easyocr_extract_text(reader.readtext(np.array(_preprocess_image(image, preprocess)))),
        )
        for idx, image in enumerate(images, start=1)
    ]


def _rapidocr_extract_text(result) -> str:
    lines: List[str] = []
    if not result:
        return ""
    for item in result:
        if item and len(item) >= 2:
            text = str(item[1]).strip()
            if text:
                lines.append(text)
    return "\n".join(lines)


def _ocr_with_rapidocr(path: Path, options: Dict) -> List[OCRPage]:
    if not convert_from_path or RapidOCR is None or np is None:
        raise RuntimeError("缺少 rapidocr-onnxruntime/pdf2image/numpy。")
    dpi = int(options["dpi"])
    preprocess = str(options.get("preprocess") or "none")
    ocr_engine = RapidOCR()
    images = _images_from_pdf(path, dpi)
    pages: List[OCRPage] = []
    for idx, image in enumerate(images, start=1):
        result, _ = ocr_engine(np.array(_preprocess_image(image, preprocess)))
        pages.append(OCRPage(number=idx, text=_rapidocr_extract_text(result)))
    return pages


def _paddle_extract_text(result) -> str:
    lines: List[str] = []
    if not result:
        return ""
    if len(result) == 1 and isinstance(result[0], list) and result[0] and isinstance(result[0][0], list):
        result = result[0]
    for item in result:
        if item and len(item) >= 2:
            text_info = item[1]
            if isinstance(text_info, (list, tuple)) and text_info:
                text = str(text_info[0]).strip()
                if text:
                    lines.append(text)
    return "\n".join(lines)


def _ocr_with_paddle(path: Path, options: Dict) -> List[OCRPage]:
    if not convert_from_path or not PaddleOCR or np is None:
        raise RuntimeError("缺少 paddleocr/pdf2image/numpy。")
    lang = str(options["paddle_lang"])
    dpi = int(options["dpi"])
    preprocess = str(options.get("preprocess") or "none")
    use_angle_cls = bool(options.get("paddle_use_angle_cls"))
    use_gpu = bool(options.get("paddle_use_gpu"))
    ocr_engine = PaddleOCR(use_angle_cls=use_angle_cls, lang=lang, use_gpu=use_gpu)
    images = _images_from_pdf(path, dpi)
    pages: List[OCRPage] = []
    for idx, image in enumerate(images, start=1):
        result = ocr_engine.ocr(np.array(_preprocess_image(image, preprocess)), cls=use_angle_cls)
        pages.append(OCRPage(number=idx, text=_paddle_extract_text(result)))
    return pages


def _ocr_with_pypdf2(path: Path) -> List[OCRPage]:
    if not PdfReader:
        raise RuntimeError("缺少 PyPDF2。")
    reader = PdfReader(str(path))
    pages: List[OCRPage] = []
    for idx, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception as exc:  # noqa: BLE001
            LOGGER.warning("读取 PDF 第 %d 页失败：%s", idx, exc)
            text = ""
        pages.append(OCRPage(number=idx, text=text))
    return pages


def _is_engine_available(engine: str) -> bool:
    return {
        "paddle": bool(convert_from_path and PaddleOCR and np is not None),
        "easyocr": bool(convert_from_path and easyocr and np is not None),
        "rapidocr": bool(convert_from_path and RapidOCR and np is not None),
        "tesseract": bool(convert_from_path and pytesseract),
        "pypdf2": bool(PdfReader),
    }.get(engine, False)


def _ocr_auto(path: Path, options: Dict) -> List[OCRPage]:
    priority = options.get("priority") or []
    candidates = [item for item in priority if _is_engine_available(item)]
    if not candidates:
        if PdfReader:
            return _ocr_with_pypdf2(path)
        raise RuntimeError("未找到可用 OCR 引擎，请检查依赖安装情况。")
    for engine in candidates:
        try:
            if engine == "paddle":
                return _ocr_with_paddle(path, options)
            if engine == "easyocr":
                return _ocr_with_easyocr(path, options)
            if engine == "rapidocr":
                return _ocr_with_rapidocr(path, options)
            if engine == "tesseract":
                return _ocr_with_tesseract(path, options)
            if engine == "pypdf2":
                return _ocr_with_pypdf2(path)
        except Exception as exc:  # noqa: BLE001
            LOGGER.warning("OCR(%s) 失败，尝试下一个引擎：%s", engine, exc)
    raise RuntimeError("OCR 自动流程失败，请检查日志。")


_OCR_ENGINE_META: Dict[str, Dict[str, str]] = {
    "paddle": {
        "description": "PaddleOCR（百度飞桨，精度高，支持中英文，推荐）",
        "packages_needed": "paddlepaddle, paddleocr, pdf2image, Pillow",
    },
    "easyocr": {
        "description": "EasyOCR（多语言，纯 Python，精度较好）",
        "packages_needed": "easyocr, pdf2image, numpy, Pillow",
    },
    "rapidocr": {
        "description": "RapidOCR（轻量 ONNX，无 GPU 依赖，安装最简单）",
        "packages_needed": "rapidocr-onnxruntime, pdf2image, numpy, Pillow",
    },
    "tesseract": {
        "description": "Tesseract OCR（经典引擎，需系统安装 tesseract 可执行文件）",
        "packages_needed": "pytesseract, pdf2image, Pillow + 系统 tesseract",
    },
    "pypdf2": {
        "description": "PyPDF2 文本提取（仅限可选中文字 PDF，无图像 OCR 能力）",
        "packages_needed": "PyPDF2（已随服务安装）",
    },
}


def describe_ocr_engines() -> List[Dict[str, object]]:
    """Return live availability and metadata for every supported OCR engine.

    Result reflects the current Python environment – call at request time,
    not at import time, so it picks up packages installed after server start.
    """
    return [
        {
            "key": engine,
            "available": _is_engine_available(engine),
            "description": meta["description"],
            "packages_needed": meta["packages_needed"],
        }
        for engine, meta in _OCR_ENGINE_META.items()
    ]


def _read_pdf_metadata(path: Path) -> Dict[str, str]:
    if not PdfReader:
        return {}
    try:
        reader = PdfReader(str(path))
    except Exception:  # noqa: BLE001
        return {}
    info = reader.metadata or {}
    return {key.lstrip("/").lower(): str(v) for key, v in info.items() if v}


class WileyPDFParser(BaseParser):
    """Parser for Wiley PDFs via OCR."""

    suffixes: Sequence[str] = (".pdf",)
    parser = "pdf"
    content_type = "pdf"
    para_tags: List[str] = []
    table_tags: List[str] = []
    figure_tags: List[str] = []

    @classmethod
    def supports(cls, path, raw_text: str) -> bool:
        return path.suffix.lower() == ".pdf" and "wiley" in path.stem.lower()

    @classmethod
    def open_file(cls, filepath: str) -> OCRDocument:
        return ocr(filepath)

    @classmethod
    def parsing(cls, document: OCRDocument) -> List[Paragraph]:
        paragraphs: List[Paragraph] = []
        for page in document.pages:
            for local_idx, chunk in enumerate(chunk_text(page.text), start=1):
                cleaned = clean_text(chunk)
                if not cleaned:
                    continue
                paragraphs.append(
                    Paragraph(
                        idx=f"{page.number}.{local_idx}",
                        type=classify_paragraph(cleaned),
                        content=chunk,
                        clean_text=cleaned,
                        intermediate_step={"page": page.number},
                    )
                )
        return paragraphs

    @classmethod
    def get_metadata(cls, document: OCRDocument) -> Metadata:
        metadata = document.raw_metadata
        first_page_text = document.pages[0].text if document.pages else ""
        return Metadata(
            doi=guess_doi(document.full_text) or None,
            title=guess_title(first_page_text, metadata) or None,
            journal=guess_journal(metadata) or None,
            date=guess_date(document.full_text, metadata) or None,
            author_list=guess_authors(metadata),
        )


register_parser("wiley_pdf", WileyPDFParser, priority=80)

__all__ = ["ocr", "describe_ocr_engines", "WileyPDFParser"]
