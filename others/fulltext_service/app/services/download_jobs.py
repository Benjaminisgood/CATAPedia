"""Task handlers for asynchronous download jobs."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4

from app.core.config import settings
from app.db.models import DownloadRecord
from app.db.session import SessionLocal
from app.services.download_service import download_fulltexts
from app.services.task_queue import register_task_handler

LOGGER = logging.getLogger(__name__)

TASK_TYPE_DOWNLOAD = "download"


def _handle_download(
    payload: dict[str, Any],
    log_cb: Callable[[str], None],
) -> dict[str, Any]:
    """Execute a download job from the task queue.

    Expected payload keys:
    - ``dois``: list of DOI strings
    - ``output_dir``: optional output directory path (str)
    - ``provider``: optional provider name
    """
    dois = payload.get("dois") or []
    if not dois:
        raise ValueError("payload 缺少 dois 字段")

    output_dir_str = payload.get("output_dir")
    output_dir = Path(output_dir_str) if output_dir_str else settings.download_dir

    provider = payload.get("provider") or None

    results = download_fulltexts(
        dois,
        output_dir=output_dir,
        provider=provider,
        log_cb=log_cb,
    )

    # Persist download records
    session = SessionLocal()
    try:
        for doi, file_path in results.items():
            record = DownloadRecord(
                id=uuid4().hex,
                doi=doi,
                provider=provider or "auto",
                content_type=Path(file_path).suffix.lstrip(".") or "unknown",
                file_path=file_path,
                status="success",
                error="",
            )
            session.add(record)

        failed_dois = [doi for doi in dois if doi not in results]
        for doi in failed_dois:
            record = DownloadRecord(
                id=uuid4().hex,
                doi=doi,
                provider=provider or "auto",
                content_type="unknown",
                file_path=None,
                status="failed",
                error="未能通过任何 provider 下载",
            )
            session.add(record)

        session.commit()
    except Exception:
        session.rollback()
    finally:
        session.close()

    return {
        "success_count": len(results),
        "failed_count": len(dois) - len(results),
        "files": results,
    }


# Register on import
register_task_handler(TASK_TYPE_DOWNLOAD, _handle_download)
