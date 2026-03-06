"""Fetch HTML full text from Royal Society of Chemistry (RSC) publications."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

import requests

from app.core.config import settings
from app.fetchers.base import BaseFetcher
from app.fetchers.registry import register_fetcher
from app.fetchers.utils import sanitize_filename


class RSCFetcher(BaseFetcher):
    name = "rsc"
    output_suffix = ".html"
    content_type = "html"
    description = "Royal Society of Chemistry 全文 HTML（无需 API Key，依赖机构 IP 授权）"

    @classmethod
    def is_configured(cls) -> bool:
        return True

    def __init__(self, *, sleep_seconds: float | None = None) -> None:
        super().__init__(sleep_seconds=sleep_seconds if sleep_seconds is not None else settings.fetcher_sleep_seconds)
        self.url_template = settings.rsc_fetch_url_template

    def fetch(self, doi: str, target_dir: Path) -> Path:
        target_dir.mkdir(parents=True, exist_ok=True)

        url = self.url_template.format(doi=quote(doi, safe="/"))
        headers = {
            "User-Agent": settings.request_user_agent,
            "Accept": "text/html,application/xhtml+xml",
        }
        response = requests.get(
            url,
            headers=headers,
            timeout=settings.request_timeout_seconds,
            allow_redirects=True,
        )
        if response.status_code != 200:
            raise RuntimeError(f"RSC 下载失败：status={response.status_code} url={url}")

        filepath = target_dir / f"{sanitize_filename(doi)}{self.output_suffix}"
        filepath.write_text(response.text, encoding=response.encoding or "utf-8")
        self._sleep()
        return filepath


register_fetcher(RSCFetcher.name, RSCFetcher)
