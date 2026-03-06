"""Pydantic request/response schemas for the fulltext service API."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

OutputFormat = Literal["json", "md", "both"]


# ---------------------------------------------------------------------------
# Task (generic)
# ---------------------------------------------------------------------------


class TaskCreateRequest(BaseModel):
    task_type: str = Field(min_length=1, max_length=64)
    payload: dict[str, object] = Field(default_factory=dict)


class TaskCreateResponse(BaseModel):
    task_id: str
    status: str


class TaskSnapshotResponse(BaseModel):
    task_id: str
    task_type: str
    status: str
    payload: dict[str, object] = Field(default_factory=dict)
    result: dict[str, object] = Field(default_factory=dict)
    logs: list[str] = Field(default_factory=list)
    next_line: int = 0
    error: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    updated_at: datetime


class TaskListItem(BaseModel):
    task_id: str
    task_type: str
    status: str
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    updated_at: datetime


class TaskListResponse(BaseModel):
    total: int
    items: list[TaskListItem]


# ---------------------------------------------------------------------------
# Providers
# ---------------------------------------------------------------------------


class FetcherRead(BaseModel):
    key: str
    content_type: str
    output_suffix: str
    description: str = ""
    configured: bool = True


class ParserRead(BaseModel):
    key: str
    content_type: str
    suffixes: str
    priority: str


class OcrEngineRead(BaseModel):
    key: str
    available: bool
    description: str
    packages_needed: str


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------


class DownloadJobRequest(BaseModel):
    dois: list[str] = Field(min_length=1)
    provider: str | None = None
    output_dir: str | None = None


class DownloadJobCreateResponse(BaseModel):
    job_id: str
    status: str


class DownloadRecordRead(BaseModel):
    id: str
    doi: str
    provider: str
    content_type: str
    file_path: str | None = None
    status: str
    error: str
    task_id: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class DownloadRecordListResponse(BaseModel):
    total: int
    items: list[DownloadRecordRead]


# ---------------------------------------------------------------------------
# Convert
# ---------------------------------------------------------------------------


class ConvertJobRequest(BaseModel):
    input_path: str = Field(min_length=1)
    output_dir: str | None = None
    parser: str | None = None
    output_format: OutputFormat = "json"


class ConvertJobCreateResponse(BaseModel):
    job_id: str
    status: str


class ConvertRecordRead(BaseModel):
    id: str
    source_file: str
    parser: str | None = None
    output_format: str
    output_files: list[str] = Field(default_factory=list)
    status: str
    error: str
    task_id: str | None = None
    created_at: datetime

    @classmethod
    def from_orm_row(cls, row) -> "ConvertRecordRead":
        try:
            output_files = json.loads(row.output_files or "[]")
        except (ValueError, TypeError):
            output_files = []
        return cls(
            id=row.id,
            source_file=row.source_file,
            parser=row.parser,
            output_format=row.output_format,
            output_files=output_files,
            status=row.status,
            error=row.error,
            task_id=row.task_id,
            created_at=row.created_at,
        )


class ConvertRecordListResponse(BaseModel):
    total: int
    items: list[ConvertRecordRead]
