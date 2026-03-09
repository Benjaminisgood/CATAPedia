from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from benpdfmd_api.core.config import get_settings
from benpdfmd_api.db.session import get_db
from benpdfmd_api.services.conversion_service import ConversionService
from benpdfmd_api.web.deps import get_session_user
from benpdfmd_api.web.templating import render_template

router = APIRouter(tags=["pages"])


@router.get("/", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    user = get_session_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    settings = get_settings()
    service = ConversionService(settings)
    converters = service.list_converters()
    jobs = service.list_recent_jobs(db, limit=20)

    return render_template(
        request,
        "dashboard.html",
        {
            "title": "Benpdfmd",
            "current_user": user,
            "converters": converters,
            "default_converter": service.default_converter(),
            "jobs": jobs,
            "theme": {
                "primary": "#0b6e4f",
                "secondary": "#f4a261",
                "canvas": "#f4f8f5",
                "ink": "#182026",
            },
        },
    )


@router.get("/portal")
def portal() -> RedirectResponse:
    return RedirectResponse("/", status_code=303)
