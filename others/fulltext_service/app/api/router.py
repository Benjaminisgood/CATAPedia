from fastapi import APIRouter

from app.api.routers.convert import router as convert_router
from app.api.routers.download import router as download_router
from app.api.routers.providers import router as providers_router
from app.api.routers.tasks import router as tasks_router

api_router = APIRouter()
api_router.include_router(providers_router)
api_router.include_router(download_router)
api_router.include_router(convert_router)
api_router.include_router(tasks_router)
