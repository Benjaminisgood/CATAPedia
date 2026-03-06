"""Springer/Nature full-text fetcher using the OpenAccess JATS API."""

from __future__ import annotations

from pathlib import Path

import requests

from app.core.config import settings
from app.fetchers.base import BaseFetcher
from app.fetchers.registry import register_fetcher
from app.fetchers.utils import sanitize_filename


class SpringerFetcher(BaseFetcher):
    name = "springer"
    output_suffix = ".xml"
    content_type = "xml"
    description = "Springer/Nature OpenAccess JATS XML（需要 SPRINGER_OPEN_ACCESS_KEY）"

    @classmethod
    def is_configured(cls) -> bool:
        return bool(settings.springer_open_access_key)

    def __init__(self, *, api_key: str | None = None, sleep_seconds: float | None = None) -> None:
        super().__init__(sleep_seconds=sleep_seconds if sleep_seconds is not None else settings.fetcher_sleep_seconds)
        self.api_key = api_key or settings.springer_open_access_key
        if not self.api_key:
            raise RuntimeError("缺少 SPRINGER_OPEN_ACCESS_KEY，请在 .env 中配置。")

    def fetch(self, doi: str, target_dir: Path) -> Path:
        target_dir.mkdir(parents=True, exist_ok=True)

        params = {"q": f"doi:{doi}", "api_key": self.api_key}
        headers = {
            "User-Agent": settings.request_user_agent,
            "Accept": "application/json",
        }
        response = requests.get(
            settings.springer_open_access_api_base,
            params=params,
            headers=headers,
            timeout=settings.request_timeout_seconds,
        )
        if response.status_code != 200:
            raise RuntimeError(
                f"Springer API 调用失败：status={response.status_code} body={response.text[:200]}"
            )

        data = response.json()
        records = data.get("records") or []
        if not records:
            raise RuntimeError(f"Springer API 未返回记录：doi={doi}")

        download_url: str | None = None
        for record in records:
            for entry in record.get("url", []):
                format_value = (entry.get("format") or "").lower()
                if "xml" in format_value or "jats" in format_value:
                    download_url = entry.get("value")
                    break
            if download_url:
                break

        if not download_url:
            raise RuntimeError(f"Springer API 未提供 XML 下载链接：doi={doi}")

        xml_response = requests.get(
            download_url,
            headers={"User-Agent": settings.request_user_agent, "Accept": "application/xml"},
            timeout=settings.request_timeout_seconds,
        )
        if xml_response.status_code != 200:
            raise RuntimeError(
                f"Springer XML 下载失败：status={xml_response.status_code} body={xml_response.text[:200]}"
            )

        filepath = target_dir / f"{sanitize_filename(doi)}{self.output_suffix}"
        filepath.write_text(xml_response.text, encoding="utf-8")
        self._sleep()
        return filepath


register_fetcher(SpringerFetcher.name, SpringerFetcher)
