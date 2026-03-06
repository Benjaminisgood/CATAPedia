"""Built-in fetcher providers – imported here to trigger self-registration."""

from __future__ import annotations

import logging
from importlib import import_module

LOGGER = logging.getLogger(__name__)

PROVIDER_MODULES = ("elsevier", "springer", "acs", "wiley", "rsc", "scihub")
_LOADED: list[str] = []

for _name in PROVIDER_MODULES:
    try:
        import_module(f".{_name}", __name__)
    except Exception as _exc:  # pragma: no cover
        LOGGER.warning("fetcher provider %s 加载失败，已跳过：%s", _name, _exc)
        continue
    _LOADED.append(_name)

__all__ = _LOADED
