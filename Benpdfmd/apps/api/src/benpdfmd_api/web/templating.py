from __future__ import annotations

from fastapi import Request
from fastapi.templating import Jinja2Templates

from benpdfmd_api.core.config import get_settings

templates = Jinja2Templates(directory=str(get_settings().TEMPLATES_DIR))


def render_template(request: Request, template_name: str, context: dict):
    full_context = {"request": request, **context}
    return templates.TemplateResponse(template_name, full_context)
