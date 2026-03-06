"""Fallback fetcher that pulls PDFs via Sci-Hub mirrors."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Iterable, Iterator, Optional, Sequence, Tuple
from urllib.parse import urljoin

import requests

from app.core.config import settings
from app.fetchers.base import BaseFetcher
from app.fetchers.registry import register_fetcher
from app.fetchers.utils import sanitize_filename

LOGGER = logging.getLogger(__name__)

PDF_SRC_PATTERNS = (
    re.compile(r'<iframe[^>]+src=["\'](?P<src>[^"\']+)["\']', re.IGNORECASE),
    re.compile(r'<embed[^>]+src=["\'](?P<src>[^"\']+)["\']', re.IGNORECASE),
    re.compile(r'id=["\']pdf["\'][^>]+src=["\'](?P<src>[^"\']+)["\']', re.IGNORECASE),
    re.compile(r'id=["\']pdf["\'][^>]+href=["\'](?P<src>[^"\']+)["\']', re.IGNORECASE),
)


class SciHubFetcher(BaseFetcher):
    name = "scihub"
    output_suffix = ".pdf"
    content_type = "pdf"
    description = "Sci-Hub 镜像（PDF 兜底，需在 SCIHUB_BASE_URLS 中配置至少一个可访问镜像）"

    @classmethod
    def is_configured(cls) -> bool:
        return bool(settings.scihub_base_urls)

    def __init__(
        self,
        *,
        base_urls: Sequence[str] | None = None,
        sleep_seconds: float | None = None,
    ) -> None:
        super().__init__(sleep_seconds=sleep_seconds if sleep_seconds is not None else settings.fetcher_sleep_seconds)
        urls = list(base_urls or settings.scihub_base_urls or [])
        self.base_urls = [url.rstrip("/") for url in urls if url]
        if not self.base_urls:
            raise RuntimeError("未配置有效的 Sci-Hub 镜像地址。")

    def fetch(self, doi: str, target_dir: Path) -> Path:
        last_error: Exception | None = None
        for base_url in self.base_urls:
            try:
                return self._download_from_base(base_url, doi, target_dir)
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                LOGGER.warning("Sci-Hub 镜像 %s 下载失败：%s", base_url, exc)
        raise RuntimeError(f"Sci-Hub 下载失败：doi={doi} | last_error={last_error}")

    def fetch_many(
        self,
        dois: Iterable[str],
        target_dir: Path,
    ) -> Iterator[Tuple[str, Optional[Path], Optional[Exception]]]:
        for doi in dois:
            try:
                path = self.fetch(doi, target_dir)
            except Exception as exc:  # noqa: BLE001
                yield doi, None, exc
            else:
                yield doi, path, None

    def _download_from_base(self, base_url: str, doi: str, target_dir: Path) -> Path:
        page_url = urljoin(f"{base_url}/", doi)
        headers = {
            "User-Agent": settings.request_user_agent,
            "Referer": base_url,
            "Accept": "text/html,application/xhtml+xml",
        }
        response = requests.get(
            page_url,
            headers=headers,
            timeout=settings.request_timeout_seconds,
            allow_redirects=True,
        )
        if response.status_code != 200:
            raise RuntimeError(f"Sci-Hub 页面访问失败：status={response.status_code} url={page_url}")

        pdf_src = self._extract_pdf_src(response.text)
        if not pdf_src:
            raise RuntimeError("Sci-Hub 页面未找到 PDF 下载链接。")

        pdf_url = urljoin(f"{base_url}/", pdf_src)
        pdf_response = requests.get(
            pdf_url,
            headers={
                "User-Agent": settings.request_user_agent,
                "Referer": page_url,
                "Accept": "application/pdf",
            },
            timeout=settings.request_timeout_seconds,
            stream=True,
        )
        if pdf_response.status_code != 200:
            raise RuntimeError(f"Sci-Hub PDF 下载失败：status={pdf_response.status_code} url={pdf_url}")

        target_dir.mkdir(parents=True, exist_ok=True)
        filepath = target_dir / f"{sanitize_filename(doi)}{self.output_suffix}"
        with filepath.open("wb") as f:
            for chunk in pdf_response.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
        self._sleep()
        return filepath

    @staticmethod
    def _extract_pdf_src(html: str) -> str | None:
        for pattern in PDF_SRC_PATTERNS:
            match = pattern.search(html)
            if not match:
                continue
            src = match.group("src").strip()
            if src and ".pdf" in src.lower():
                return src
        return None


register_fetcher(SciHubFetcher.name, SciHubFetcher)
