from __future__ import annotations

from pathlib import Path
from typing import Annotated

from pydantic import BeforeValidator, Field
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def _split_csv(value: str | list[str] | tuple[str, ...]) -> list[str]:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    if isinstance(value, (list, tuple)):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


CsvList = Annotated[list[str], NoDecode, BeforeValidator(_split_csv)]
PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "CATAPEDIA FullPDF Service"
    app_version: str = "0.1.0"
    api_prefix: str = "/api"

    cors_origins: CsvList = Field(default_factory=lambda: ["*"])

    request_timeout_seconds: int = 60
    request_user_agent: str = "catapedia-fullpdf/0.1"

    download_dir: Path = PROJECT_ROOT / "downloads"
    elsevier_api_key: str | None = None
    springer_open_access_key: str | None = None
    springer_meta_api_key: str | None = None
    springer_open_access_api_base: str = "https://api.springernature.com/openaccess/jats"
    springer_meta_api_base: str = "https://api.springernature.com/meta/v2/json"

    agent_browser_cmd: str = "agent-browser"
    agent_browser_provider: str | None = None
    agent_browser_headed: bool = False
    agent_browser_command_timeout_seconds: int = 45
    agent_browser_session_prefix: str = "catapedia-pdf"

    browser_wait_load_state: str = "networkidle"
    browser_wait_after_click_ms: int = 1200

    max_pdf_candidates: int = 12
    allow_page_pdf_fallback: bool = False
    reject_blocked_pdf: bool = True


settings = Settings()
