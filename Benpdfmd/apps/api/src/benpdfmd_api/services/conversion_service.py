from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from uuid import uuid4

from sqlalchemy.orm import Session

from benpdfmd_api.core.config import Settings
from benpdfmd_api.models import ConversionJob
from benpdfmd_api.repositories.conversion_jobs_repo import (
    create_conversion_job,
    find_succeeded_job_by_pdf_hash,
    get_conversion_job,
    list_conversion_jobs,
)
from benpdfmd_api.schemas.converter import ConverterDescriptor
from benpdfmd_api.services.converters.base import EngineConversionRequest
from benpdfmd_api.services.converters.registry import get_converter_registry


class ConversionService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.registry = get_converter_registry()

    def list_converters(self) -> list[ConverterDescriptor]:
        return self.registry.list_descriptors()

    def default_converter(self) -> str:
        preferred = self.settings.DEFAULT_CONVERTER.strip().lower()
        if preferred:
            converter = self.registry.get(preferred)
            if converter is not None:
                available, _ = converter.is_available()
                if available:
                    return preferred
        return self.registry.resolve_default()

    def list_recent_jobs(self, db: Session, *, limit: int = 20) -> list[ConversionJob]:
        return list_conversion_jobs(db, limit=limit)

    def get_job(self, db: Session, *, job_id: int) -> ConversionJob | None:
        return get_conversion_job(db, job_id=job_id)

    def convert_pdf_bytes(
        self,
        db: Session,
        *,
        original_filename: str,
        content: bytes,
        engine_name: str,
        options: dict,
        created_by: str,
    ) -> tuple[ConversionJob, bool]:
        if not content:
            raise ValueError("empty_pdf")
        if not content.lstrip().startswith(b"%PDF"):
            raise ValueError("invalid_pdf_header")

        pdf_sha256 = hashlib.sha256(content).hexdigest()
        cached_job = find_succeeded_job_by_pdf_hash(db, pdf_sha256=pdf_sha256)
        if cached_job:
            if cached_job.stored_md_path and Path(cached_job.stored_md_path).exists():
                return cached_job, True
            raise RuntimeError("cached_markdown_missing_for_existing_pdf")

        converter = self.registry.get(engine_name)
        if converter is None:
            raise KeyError(engine_name)

        available, install_hint = converter.is_available()
        if not available:
            message = install_hint or f"converter_{engine_name}_not_available"
            raise RuntimeError(message)

        token = uuid4().hex
        safe_filename = Path(original_filename).name
        pdf_path = self.settings.UPLOADS_DIR / f"{token}.pdf"
        work_output_dir = self.settings.MARKDOWN_DIR / token
        final_markdown_path = self.settings.MARKDOWN_DIR / f"{token}.md"

        self.settings.ensure_data_dirs()
        work_output_dir.mkdir(parents=True, exist_ok=True)
        pdf_path.write_bytes(content)

        options_json = json.dumps(options, sort_keys=True, ensure_ascii=True)

        try:
            result = converter.convert(
                EngineConversionRequest(pdf_path=pdf_path, output_dir=work_output_dir, options=options)
            )
            if result.markdown_path is not None:
                markdown_text = result.markdown_path.read_text(encoding="utf-8", errors="ignore")
                shutil.copy2(result.markdown_path, final_markdown_path)
            else:
                markdown_text = (result.markdown_text or "").strip()
                final_markdown_path.write_text(markdown_text, encoding="utf-8")

            return create_conversion_job(
                db,
                original_filename=safe_filename,
                stored_pdf_path=str(pdf_path),
                stored_md_path=str(final_markdown_path),
                pdf_sha256=pdf_sha256,
                engine_name=engine_name,
                status="succeeded",
                error_detail=None,
                options_json=options_json,
                md_char_count=len(markdown_text),
                markdown_excerpt=markdown_text[:2000] if markdown_text else None,
                created_by=created_by,
            ), False
        except Exception as exc:
            return create_conversion_job(
                db,
                original_filename=safe_filename,
                stored_pdf_path=str(pdf_path),
                stored_md_path=None,
                pdf_sha256=pdf_sha256,
                engine_name=engine_name,
                status="failed",
                error_detail=str(exc),
                options_json=options_json,
                md_char_count=0,
                markdown_excerpt=None,
                created_by=created_by,
            ), False
