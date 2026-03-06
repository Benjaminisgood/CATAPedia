from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse

from app.core.config import settings
from app.models.schemas import PdfFetchInfoResponse, PdfFetchRequest
from app.services.agent_browser import AgentBrowserUnavailableError
from app.services.pdf_service import PdfDownloadError, PdfDownloadService

router = APIRouter(prefix="/pdf", tags=["pdf"])
pdf_service = PdfDownloadService(settings=settings)


@router.post(
    "/fetch",
    response_class=FileResponse,
    responses={200: {"content": {"application/pdf": {}}}},
)
async def fetch_pdf(request: PdfFetchRequest) -> FileResponse:
    try:
        result = await run_in_threadpool(
            pdf_service.fetch_pdf_by_doi,
            request.doi,
            request.force,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except AgentBrowserUnavailableError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except PdfDownloadError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    headers = {"X-CATAPEDIA-DOI": result.normalized_doi, "X-CATAPEDIA-Strategy": result.strategy}
    if result.source_url:
        headers["X-CATAPEDIA-Source-URL"] = result.source_url

    return FileResponse(
        path=result.file_path,
        media_type="application/pdf",
        filename=result.file_name,
        headers=headers,
    )


@router.get(
    "/fetch",
    response_class=FileResponse,
    responses={200: {"content": {"application/pdf": {}}}},
)
async def fetch_pdf_by_query(
    doi: str = Query(min_length=3),
    force: bool = Query(default=False),
) -> FileResponse:
    return await fetch_pdf(PdfFetchRequest(doi=doi, force=force))


@router.post("/fetch-info", response_model=PdfFetchInfoResponse)
async def fetch_pdf_info(request: PdfFetchRequest) -> PdfFetchInfoResponse:
    try:
        result = await run_in_threadpool(
            pdf_service.fetch_pdf_by_doi,
            request.doi,
            request.force,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except AgentBrowserUnavailableError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except PdfDownloadError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return PdfFetchInfoResponse(
        doi=result.doi,
        normalized_doi=result.normalized_doi,
        file_name=result.file_name,
        file_path=str(result.file_path),
        file_size=result.file_size,
        source_url=result.source_url,
        from_cache=result.from_cache,
        strategy=result.strategy,
    )
