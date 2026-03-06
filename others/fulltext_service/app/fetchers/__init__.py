"""Fetcher toolkit – download full-text assets from multiple publishers."""

from __future__ import annotations

from app.fetchers.base import BaseFetcher
from app.fetchers.registry import available_fetchers, describe_fetchers, get_fetcher, register_fetcher

# Trigger provider self-registration
from app.fetchers.providers import __all__ as _PROVIDERS  # noqa: F401

__all__ = [
    "BaseFetcher",
    "available_fetchers",
    "describe_fetchers",
    "get_fetcher",
    "register_fetcher",
]
