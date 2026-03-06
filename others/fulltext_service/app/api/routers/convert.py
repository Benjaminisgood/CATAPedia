"""Convert job and record endpoints."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import settings
from app.db.models import ConvertRecord
from app.models.schemas import (
    ConvertJobCreateResponse,
    ConvertJobRequest,
    ConvertRecordListResponse,
    ConvertRecordRead,
    TaskListResponse,
    TaskSnapshotResponse,
)
from app.services.task_queue import enqueue_task, get_task_snapshot, list_task_snapshots

router = APIRouter(prefix="/convert", tags=["convert"])


@router.post("/jobs", response_model=ConvertJobCreateResponse)
def create_convert_job(request: ConvertJobRequest) -> ConvertJobCreateResponse:
    payload: dict = {"input_path": request.input_path, "output_format": request.output_format}
    if request.output_dir:
        payload["output_dir"] = request.output_dir
    if request.parser:
        payload["parser"] = request.parser
    task_id = enqueue_task("convert", payload)
    return ConvertJobCreateResponse(job_id=task_id, status="queued")


@router.get("/jobs", response_model=TaskListResponse)
def list_convert_jobs(
    status: str | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> TaskListResponse:
    items, total = list_task_snapshots(
        task_type="convert", status=status, offset=offset, limit=limit
    )
    return TaskListResponse(total=total, items=items)


@router.get("/jobs/{job_id}", response_model=TaskSnapshotResponse)
def get_convert_job(
    job_id: str,
    from_line: int = Query(default=0, ge=0),
) -> TaskSnapshotResponse:
    snapshot = get_task_snapshot(task_id=job_id, from_line=from_line)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return TaskSnapshotResponse.model_validate(snapshot)


@router.get("/records", response_model=ConvertRecordListResponse)
def list_convert_records(
    source_file: str | None = Query(default=None),
    status: str | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> ConvertRecordListResponse:
    query = db.query(ConvertRecord)
    if source_file:
        query = query.filter(ConvertRecord.source_file == source_file)
    if status:
        query = query.filter(ConvertRecord.status == status)
    total = query.count()
    rows = (
        query.order_by(ConvertRecord.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    items = [ConvertRecordRead.from_orm_row(r) for r in rows]
    return ConvertRecordListResponse(total=total, items=items)


@router.get("/records/{record_id}/download")
def download_convert_output(record_id: str, db: Session = Depends(get_db)) -> FileResponse:
    row = db.query(ConvertRecord).filter(ConvertRecord.id == record_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="转换记录不存在")
    if row.status != "success":
        raise HTTPException(status_code=409, detail="转换尚未成功完成")

    record = ConvertRecordRead.from_orm_row(row)
    if not record.output_files:
        raise HTTPException(status_code=404, detail="该记录无输出文件")

    # Return the first output file (JSON preferred over md)
    file_path = Path(record.output_files[0])
    convert_root = settings.convert_dir.resolve()
    try:
        file_path.resolve().relative_to(convert_root)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail="非法下载路径") from exc

    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail="文件不存在")

    media_type = "application/json" if file_path.suffix == ".json" else "text/markdown; charset=utf-8"
    return FileResponse(file_path, media_type=media_type, filename=file_path.name)
