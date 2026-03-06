"""Generic task management endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.models.schemas import (
    TaskCreateRequest,
    TaskCreateResponse,
    TaskListResponse,
    TaskSnapshotResponse,
)
from app.services.task_queue import enqueue_task, get_task_snapshot, list_task_snapshots

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post("", response_model=TaskCreateResponse)
def create_task(payload: TaskCreateRequest) -> TaskCreateResponse:
    try:
        task_id = enqueue_task(payload.task_type, dict(payload.payload or {}))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return TaskCreateResponse(task_id=task_id, status="queued")


@router.get("", response_model=TaskListResponse)
def list_tasks(
    task_type: str | None = Query(default=None),
    status: str | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> TaskListResponse:
    items, total = list_task_snapshots(
        task_type=task_type, status=status, offset=offset, limit=limit
    )
    return TaskListResponse(total=total, items=items)


@router.get("/{task_id}", response_model=TaskSnapshotResponse)
def get_task(
    task_id: str,
    from_line: int = Query(default=0, ge=0),
) -> TaskSnapshotResponse:
    snapshot = get_task_snapshot(task_id=task_id, from_line=from_line)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return TaskSnapshotResponse.model_validate(snapshot)
