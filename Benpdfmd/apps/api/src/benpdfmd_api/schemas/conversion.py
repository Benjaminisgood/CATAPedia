from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ConversionJobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    original_filename: str
    stored_pdf_path: str
    stored_md_path: str | None
    pdf_sha256: str | None
    engine_name: str
    status: str
    error_detail: str | None
    options_json: str
    md_char_count: int
    markdown_excerpt: str | None
    created_by: str
    created_at: datetime
    updated_at: datetime
    cache_hit: bool = False
