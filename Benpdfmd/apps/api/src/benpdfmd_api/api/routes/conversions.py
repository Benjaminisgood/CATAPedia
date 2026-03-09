from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from benpdfmd_api.api.deps import require_user
from benpdfmd_api.core.config import get_settings
from benpdfmd_api.db.session import get_db
from benpdfmd_api.schemas.conversion import ConversionJobRead
from benpdfmd_api.services.conversion_service import ConversionService

router = APIRouter(tags=["conversions"])


def _serialize_job(item, *, cache_hit: bool) -> ConversionJobRead:
    payload = ConversionJobRead.model_validate(item)
    return payload.model_copy(update={"cache_hit": cache_hit})


@router.get("/conversions", response_model=list[ConversionJobRead])
def get_conversions(
    limit: int = 20,
    _: dict[str, str] = Depends(require_user),
    db: Session = Depends(get_db),
) -> list[ConversionJobRead]:
    service = ConversionService(get_settings())
    items = service.list_recent_jobs(db, limit=min(max(limit, 1), 100))
    return [_serialize_job(item, cache_hit=False) for item in items]


@router.get("/conversions/{job_id}", response_model=ConversionJobRead)
def get_conversion(job_id: int, _: dict[str, str] = Depends(require_user), db: Session = Depends(get_db)) -> ConversionJobRead:
    service = ConversionService(get_settings())
    item = service.get_job(db, job_id=job_id)
    if item is None:
        raise HTTPException(status_code=404, detail="conversion_not_found")
    return _serialize_job(item, cache_hit=False)


@router.get("/conversions/{job_id}/markdown")
def download_markdown(job_id: int, _: dict[str, str] = Depends(require_user), db: Session = Depends(get_db)):
    service = ConversionService(get_settings())
    item = service.get_job(db, job_id=job_id)
    if item is None:
        raise HTTPException(status_code=404, detail="conversion_not_found")
    if item.status != "succeeded" or not item.stored_md_path:
        raise HTTPException(status_code=409, detail="markdown_not_ready")

    markdown_path = Path(item.stored_md_path)
    if not markdown_path.exists():
        raise HTTPException(status_code=404, detail="markdown_file_missing")

    download_name = f"{Path(item.original_filename).stem}-{item.id}.md"
    return FileResponse(
        str(markdown_path),
        media_type="text/markdown; charset=utf-8",
        filename=download_name,
    )


@router.post("/conversions", response_model=ConversionJobRead)
async def post_conversion(
    response: Response,
    file: UploadFile = File(...),
    engine: str = Form(""),
    options_json: str = Form("{}"),
    user: dict[str, str] = Depends(require_user),
    db: Session = Depends(get_db),
) -> ConversionJobRead:
    if not file.filename:
        raise HTTPException(status_code=400, detail="missing_file_name")

    try:
        options = json.loads(options_json) if options_json else {}
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="invalid_options_json")

    if not isinstance(options, dict):
        raise HTTPException(status_code=400, detail="options_json_must_be_object")

    payload = await file.read()
    service = ConversionService(get_settings())
    selected_engine = engine.strip().lower() if engine.strip() else service.default_converter()

    try:
        item, cache_hit = service.convert_pdf_bytes(
            db,
            original_filename=file.filename,
            content=payload,
            engine_name=selected_engine,
            options=options,
            created_by=user["username"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except KeyError:
        raise HTTPException(status_code=400, detail="unknown_converter")
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    response.status_code = status.HTTP_200_OK if cache_hit else status.HTTP_201_CREATED
    return _serialize_job(item, cache_hit=cache_hit)
