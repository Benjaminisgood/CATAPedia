"""Core download logic: DOI list → full-text files via publisher fetchers."""

from __future__ import annotations

import logging
import re
from collections import deque
from pathlib import Path
from typing import Callable, Deque, Dict, List, Optional, Sequence

from app.core.config import settings
from app.fetchers import BaseFetcher, available_fetchers, describe_fetchers, get_fetcher

LOGGER = logging.getLogger(__name__)

# DOI prefix → preferred publisher fetcher
DOI_PREFIX_MAP: Dict[str, str] = {
    "10.1016": "elsevier",
    "10.1007": "springer",
    "10.1021": "acs",
    "10.1039": "rsc",
    "10.1002": "wiley",
}


def guess_provider(doi: str, default: str = "elsevier") -> str:
    prefix = doi.split("/")[0]
    return DOI_PREFIX_MAP.get(prefix, default)


def _normalize_dois(doi_input: str | Sequence[str] | None) -> List[str]:
    if doi_input is None:
        return []
    if isinstance(doi_input, str):
        tokens = re.split(r"[,\s]+", doi_input.strip())
        return [t for t in tokens if t]
    return [str(item).strip() for item in doi_input if str(item).strip()]


def download_fulltexts(
    dois: str | Sequence[str],
    *,
    output_dir: Optional[Path] = None,
    provider: Optional[str] = None,
    log_cb: Optional[Callable[[str], None]] = None,
) -> Dict[str, str]:
    """Download full texts for the given DOIs.

    Parameters
    ----------
    dois:
        One or more DOIs (string, comma-separated string, or list).
    output_dir:
        Directory to save downloaded files. Defaults to ``settings.download_dir``.
    provider:
        Force a specific provider for all DOIs. If ``None``, the provider is
        inferred from the DOI prefix.
    log_cb:
        Optional callback for progress messages (used by the task system).

    Returns
    -------
    dict
        Mapping ``doi → file_path`` for successful downloads.
    """

    def _log(msg: str) -> None:
        LOGGER.info(msg)
        if log_cb:
            log_cb(msg)

    output_dir = output_dir or settings.download_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    provider = provider.lower() if provider else None
    provider_info = describe_fetchers()
    _log(f"可用 fetcher：{list(provider_info.keys())}")

    fetcher_cache: Dict[str, BaseFetcher] = {}

    def _resolve(name: str) -> BaseFetcher:
        if name not in fetcher_cache:
            fetcher_cache[name] = get_fetcher(name)
        return fetcher_cache[name]

    registered_names = set(provider_info.keys())
    scihub_name = "scihub" if "scihub" in registered_names else None

    configured_order = [
        n.lower()
        for n in (settings.fetcher_provider_order or [])
        if isinstance(n, str)
    ]
    fallback_order: List[str] = []
    for n in configured_order:
        if n in registered_names and n != "scihub" and n not in fallback_order:
            fallback_order.append(n)
    for n in sorted(registered_names):
        if n != "scihub" and n not in fallback_order:
            fallback_order.append(n)

    if not fallback_order:
        _log("没有可用的 publisher fetcher，无法开始下载。")
        return {}

    _log(f"provider 尝试顺序（不含 Sci-Hub）：{' -> '.join(fallback_order)}")

    normalized_dois = _normalize_dois(dois)
    if not normalized_dois:
        _log("没有可下载的 DOI。")
        return {}

    raw_records: List[tuple[str, str]] = []
    for item in normalized_dois:
        provider_name = provider or guess_provider(item)
        raw_records.append((item, provider_name))

    deduped: List[tuple[str, str]] = []
    seen: set[str] = set()
    for doi_value, provider_name in raw_records:
        doi_clean = doi_value.strip()
        if not doi_clean or doi_clean in seen:
            continue
        seen.add(doi_clean)
        deduped.append((doi_clean, (provider_name or "").lower() or ""))

    if not deduped:
        _log("没有可下载的 DOI。")
        return {}

    total = len(deduped)
    _log(f"开始下载全文，共 {total} 篇，逐个 DOI 重试所有 provider。")

    def _candidate_sequence(initial: str) -> List[str]:
        sequence: List[str] = []
        if initial and initial in fallback_order:
            sequence.append(initial)
        elif initial and initial not in registered_names:
            _log(f"未注册 provider={initial}，使用默认顺序。")
        for n in fallback_order:
            if n not in sequence:
                sequence.append(n)
        return sequence

    doi_order = [d for d, _ in deduped]
    attempt_plan: Dict[str, Deque[str]] = {}
    for doi_value, initial_provider in deduped:
        candidates = _candidate_sequence(initial_provider)
        if not candidates:
            _log(f"DOI={doi_value} 未找到可用 provider，跳过。")
            continue
        attempt_plan[doi_value] = deque(candidates)

    successes: Dict[str, Path] = {}

    for provider_name in fallback_order:
        current_batch = [
            doi_value
            for doi_value in doi_order
            if doi_value in attempt_plan
            and doi_value not in successes
            and attempt_plan[doi_value]
            and attempt_plan[doi_value][0] == provider_name
        ]
        if not current_batch:
            continue

        try:
            fetcher = _resolve(provider_name)
        except Exception as exc:  # noqa: BLE001
            _log(f"provider={provider_name} 初始化失败：{exc}")
            for doi_value in current_batch:
                if attempt_plan[doi_value]:
                    attempt_plan[doi_value].popleft()
            continue

        _log(f"provider={provider_name} 尝试下载 {len(current_batch)} 篇")

        for current_doi, path, error in fetcher.fetch_many(current_batch, output_dir):
            attempt_plan[current_doi].popleft()
            if error is None and path is not None:
                successes[current_doi] = path
                attempt_plan[current_doi].clear()
                _log(f"下载成功：{current_doi} -> {path.name} (provider={provider_name})")
            elif isinstance(error, NotImplementedError):
                _log(f"provider={provider_name} 尚未实现下载逻辑，已跳过 DOI={current_doi}")
            else:
                _log(f"下载失败：{current_doi} | provider={provider_name} | {error}")

    pending = [doi_value for doi_value in doi_order if doi_value not in successes]
    if pending and scihub_name:
        try:
            fetcher = _resolve(scihub_name)
            _log(f"常规 provider 均失败，使用 Sci-Hub 兜底 {len(pending)} 篇。")
            for current_doi, path, error in fetcher.fetch_many(pending, output_dir):
                if error is None and path is not None:
                    successes[current_doi] = path
                    _log(f"Sci-Hub 下载成功：{current_doi} -> {path.name}")
                else:
                    _log(f"Sci-Hub 下载失败：{current_doi} | {error}")
        except Exception as exc:  # noqa: BLE001
            _log(f"Sci-Hub 初始化失败：{exc}")
    elif pending and not scihub_name:
        _log(f"有 {len(pending)} 篇全文使用常规 provider 下载失败，且未启用 Sci-Hub。")

    failed = [doi_value for doi_value in doi_order if doi_value not in successes]
    _log(f"全文下载流程结束：成功 {len(successes)}，失败 {len(failed)}。")
    if failed:
        sample = ", ".join(failed[:10])
        suffix = "..." if len(failed) > 10 else ""
        _log(f"仍失败的 DOI（部分）：{sample}{suffix}")

    return {doi: str(path) for doi, path in successes.items()}
