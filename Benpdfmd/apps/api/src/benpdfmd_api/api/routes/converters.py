from __future__ import annotations

from fastapi import APIRouter, Depends

from benpdfmd_api.api.deps import require_user
from benpdfmd_api.core.config import get_settings
from benpdfmd_api.schemas.converter import ConverterDescriptor
from benpdfmd_api.services.conversion_service import ConversionService

router = APIRouter(tags=["converters"])


@router.get("/converters", response_model=list[ConverterDescriptor])
def get_converters(_: dict[str, str] = Depends(require_user)) -> list[ConverterDescriptor]:
    service = ConversionService(get_settings())
    return service.list_converters()
