"""Fetch HTML full text for ACS Publications articles."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

import requests

from app.core.config import settings
from app.fetchers.base import BaseFetcher
from app.fetchers.registry import register_fetcher
from app.fetchers.utils import sanitize_filename


class ACSFetcher(BaseFetcher):
    name = "acs"
    output_suffix = ".html"
    content_type = "html"
    description = "ACS Publications 全文 HTML（ACS_API_KEY 可选，有助于绕过访问限制）"

    @classmethod
    def is_configured(cls) -> bool:
        return True  # works via DOI redirect without a key

    def __init__(self, *, sleep_seconds: float | None = None) -> None:
        super().__init__(sleep_seconds=sleep_seconds if sleep_seconds is not None else settings.fetcher_sleep_seconds)
        self.url_template = settings.acs_fetch_url_template
        self.api_key = settings.acs_api_key

    def fetch(self, doi: str, target_dir: Path) -> Path:
        target_dir.mkdir(parents=True, exist_ok=True)

        url = self.url_template.format(doi=quote(doi, safe="/"))
        headers = {
            "User-Agent": settings.request_user_agent,
            "Accept": "text/html,application/xhtml+xml",
        }
        if self.api_key:
            headers.setdefault("Authorization", f"Bearer {self.api_key}")

        response = requests.get(
            url,
            headers=headers,
            timeout=settings.request_timeout_seconds,
            allow_redirects=True,
        )
        if response.status_code != 200:
            raise RuntimeError(f"ACS 下载失败：status={response.status_code} url={url}")

        filepath = target_dir / f"{sanitize_filename(doi)}{self.output_suffix}"
        filepath.write_text(response.text, encoding=response.encoding or "utf-8")
        self._sleep()
        return filepath


register_fetcher(ACSFetcher.name, ACSFetcher)
