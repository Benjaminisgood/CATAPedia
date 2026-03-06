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

    app_name: str = "CATAPEDIA Fulltext Service"
    app_version: str = "0.1.0"
    api_prefix: str = "/api"

    base_dir: Path = PROJECT_ROOT
    sqlite_filename: str = "fulltext.db"

    cors_origins: CsvList = Field(default_factory=lambda: ["*"])

    # ---------- HTTP ----------
    request_timeout_seconds: int = 60
    request_user_agent: str = "catapedia-fulltext/0.1"

    # ---------- 下载配置 ----------
    download_dir: Path = PROJECT_ROOT / "downloads"
    fetcher_sleep_seconds: float = 2.0
    fetcher_provider_order: CsvList = Field(
        default_factory=lambda: ["elsevier", "springer", "acs", "wiley", "rsc"]
    )

    elsevier_api_key: str | None = None
    springer_open_access_api_base: str = "https://api.springernature.com/openaccess/jats"
    springer_open_access_key: str | None = None
    acs_api_key: str | None = None
    acs_fetch_url_template: str = "https://doi.org/{doi}"
    wiley_fetch_url_template: str = "https://doi.org/{doi}"
    rsc_fetch_url_template: str = "https://doi.org/{doi}"
    scihub_base_urls: CsvList = Field(
        default_factory=lambda: ["https://sci-hub.ru", "https://sci-hub.st", "https://sci-hub.sg"]
    )

    # ---------- 转换配置 ----------
    convert_dir: Path = PROJECT_ROOT / "converted"
    embed_table_figure_base64: bool = True
    default_output_format: str = "json"  # json | md | both

    # ---------- OCR 配置 ----------
    ocr_engine: str = "auto"             # auto | tesseract | paddle | easyocr | rapidocr | pypdf2
    ocr_engine_priority: CsvList = Field(
        default_factory=lambda: ["paddle", "easyocr", "rapidocr", "tesseract", "pypdf2"]
    )
    ocr_lang: str = "eng"
    ocr_dpi: int = 300
    ocr_preprocess: str = "none"         # none | grayscale | binarize | sharpen
    ocr_tesseract_config: str = ""
    ocr_easyocr_langs: CsvList = Field(default_factory=lambda: ["en"])
    ocr_easyocr_gpu: bool = False
    ocr_paddle_lang: str = "en"
    ocr_paddle_use_angle_cls: bool = True
    ocr_paddle_use_gpu: bool = False

    # ---------- 任务队列 ----------
    task_worker_concurrency: int = 2
    task_poll_interval_seconds: float = 0.5

    @property
    def database_url(self) -> str:
        db_path = self.base_dir / self.sqlite_filename
        return f"sqlite:///{db_path}"


settings = Settings()
