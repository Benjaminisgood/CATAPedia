"""Download job and record endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.db.models import DownloadRecord
from app.models.schemas import (
    DownloadJobCreateResponse,
    DownloadJobRequest,
    DownloadRecordListResponse,
    DownloadRecordRead,
    TaskListResponse,
    TaskSnapshotResponse,
)
from app.services.task_queue import enqueue_task, get_task_snapshot, list_task_snapshots

router = APIRouter(prefix="/download", tags=["download"])


@router.post("/jobs", response_model=DownloadJobCreateResponse)
def create_download_job(request: DownloadJobRequest) -> DownloadJobCreateResponse:
    payload: dict = {"dois": request.dois}
    if request.provider:
        payload["provider"] = request.provider
    if request.output_dir:
        payload["output_dir"] = request.output_dir
    task_id = enqueue_task("download", payload)
    return DownloadJobCreateResponse(job_id=task_id, status="queued")


@router.get("/jobs", response_model=TaskListResponse)
def list_download_jobs(
    status: str | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> TaskListResponse:
    items, total = list_task_snapshots(
        task_type="download", status=status, offset=offset, limit=limit
    )
    return TaskListResponse(total=total, items=items)


@router.get("/jobs/{job_id}", response_model=TaskSnapshotResponse)
def get_download_job(
    job_id: str,
    from_line: int = Query(default=0, ge=0),
) -> TaskSnapshotResponse:
    snapshot = get_task_snapshot(task_id=job_id, from_line=from_line)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return TaskSnapshotResponse.model_validate(snapshot)


@router.get("/records", response_model=DownloadRecordListResponse)
def list_download_records(
    doi: str | None = Query(default=None),
    status: str | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> DownloadRecordListResponse:
    query = db.query(DownloadRecord)
    if doi:
        query = query.filter(DownloadRecord.doi == doi)
    if status:
        query = query.filter(DownloadRecord.status == status)
    total = query.count()
    rows = (
        query.order_by(DownloadRecord.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    items = [DownloadRecordRead.model_validate(r) for r in rows]
    return DownloadRecordListResponse(total=total, items=items)
