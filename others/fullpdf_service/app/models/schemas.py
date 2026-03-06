from __future__ import annotations

from pydantic import BaseModel, Field


class PdfFetchRequest(BaseModel):
    doi: str = Field(min_length=3, max_length=512)
    force: bool = False


class PdfFetchInfoResponse(BaseModel):
    doi: str
    normalized_doi: str
    file_name: str
    file_path: str
    file_size: int
    source_url: str | None = None
    from_cache: bool
    strategy: str
