"""Task handlers for asynchronous conversion jobs."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4

from app.core.config import settings
from app.db.models import ConvertRecord
from app.db.session import SessionLocal
from app.services.convert_service import convert_path
from app.services.task_queue import register_task_handler

LOGGER = logging.getLogger(__name__)

TASK_TYPE_CONVERT = "convert"


def _handle_convert(
    payload: dict[str, Any],
    log_cb: Callable[[str], None],
) -> dict[str, Any]:
    """Execute a conversion job from the task queue.

    Expected payload keys:
    - ``input_path``: source file or directory path (str)
    - ``output_dir``: optional output directory path (str)
    - ``parser``: optional parser name
    - ``output_format``: ``"json"`` | ``"md"`` | ``"both"``
    """
    input_path_str = payload.get("input_path")
    if not input_path_str:
        raise ValueError("payload 缺少 input_path 字段")

    input_path = Path(input_path_str)
    output_dir_str = payload.get("output_dir")
    output_dir = Path(output_dir_str) if output_dir_str else settings.convert_dir
    parser_name = payload.get("parser") or None
    output_format = payload.get("output_format") or settings.default_output_format

    all_output_paths = convert_path(
        input_path,
        output_dir,
        parser_name=parser_name,
        output_format=output_format,
        log_cb=log_cb,
    )

    output_files_str = json.dumps([str(p) for p in all_output_paths], ensure_ascii=False)

    session = SessionLocal()
    try:
        record = ConvertRecord(
            id=uuid4().hex,
            source_file=str(input_path),
            parser=parser_name,
            output_format=output_format,
            output_files=output_files_str,
            status="success",
            error="",
        )
        session.add(record)
        session.commit()
    except Exception:
        session.rollback()
    finally:
        session.close()

    return {
        "output_count": len(all_output_paths),
        "output_files": [str(p) for p in all_output_paths],
        "output_dir": str(output_dir),
    }


# Register on import
register_task_handler(TASK_TYPE_CONVERT, _handle_convert)
