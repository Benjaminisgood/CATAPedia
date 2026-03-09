from __future__ import annotations

from fastapi import APIRouter

from benpdfmd_api.core.config import get_settings

from .routes import converters, conversions, system

router = APIRouter(prefix=get_settings().API_PREFIX)
router.include_router(system.router)
router.include_router(converters.router)
router.include_router(conversions.router)
