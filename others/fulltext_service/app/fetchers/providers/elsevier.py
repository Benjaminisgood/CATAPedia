"""Elsevier full-text XML fetcher."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, Iterator, Optional, Tuple
from urllib.parse import quote

import requests

from app.core.config import settings
from app.fetchers.base import BaseFetcher
from app.fetchers.registry import register_fetcher
from app.fetchers.utils import sanitize_filename


class ElsevierFetcher(BaseFetcher):
    name = "elsevier"
    base_url = "https://api.elsevier.com/content/article/doi/{doi}"
    output_suffix = ".xml"
    content_type = "xml"
    description = "Elsevier ScienceDirect 全文 XML（需要 ELSEVIER_API_KEY）"

    @classmethod
    def is_configured(cls) -> bool:
        return bool(settings.elsevier_api_key)

    def __init__(self, *, api_key: str | None = None, sleep_seconds: float | None = None) -> None:
        super().__init__(sleep_seconds=sleep_seconds if sleep_seconds is not None else settings.fetcher_sleep_seconds)
        self.api_key = api_key or settings.elsevier_api_key
        if not self.api_key:
            raise RuntimeError("缺少 ELSEVIER_API_KEY，无法下载全文。")

    def fetch(self, doi: str, target_dir: Path) -> Path:
        return self._fetch_with_client(doi, target_dir, session=None)

    def fetch_many(
        self,
        dois: Iterable[str],
        target_dir: Path,
    ) -> Iterator[Tuple[str, Optional[Path], Optional[Exception]]]:
        with requests.Session() as session:
            session.headers.update({"User-Agent": settings.request_user_agent})
            for doi in dois:
                try:
                    path = self._fetch_with_client(doi, target_dir, session=session)
                except Exception as exc:  # noqa: BLE001
                    yield doi, None, exc
                else:
                    yield doi, path, None

    def _fetch_with_client(
        self,
        doi: str,
        target_dir: Path,
        *,
        session: Optional[requests.Session],
    ) -> Path:
        target_dir.mkdir(parents=True, exist_ok=True)
        url = self.base_url.format(doi=quote(doi, safe=""))
        headers = {"X-ELS-APIKey": self.api_key, "Accept": "application/xml"}
        params = {"view": "FULL"}

        client = session or requests
        resp = client.get(url, headers=headers, params=params, timeout=settings.request_timeout_seconds)
        if resp.status_code != 200:
            raise RuntimeError(f"下载失败：doi={doi} | status={resp.status_code}")

        filepath = target_dir / f"{sanitize_filename(doi)}{self.output_suffix}"
        filepath.write_text(resp.text, encoding="utf-8")
        self._sleep()
        return filepath


register_fetcher(ElsevierFetcher.name, ElsevierFetcher)
