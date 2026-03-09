from __future__ import annotations

from pydantic import BaseModel


class ConverterDescriptor(BaseModel):
    name: str
    label: str
    description: str
    is_available: bool
    install_hint: str | None = None
    recommended_for_research: bool = False
