from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from benpdfmd_api.models import ConversionJob


def create_conversion_job(
    db: Session,
    *,
    original_filename: str,
    stored_pdf_path: str,
    stored_md_path: str | None,
    pdf_sha256: str | None,
    engine_name: str,
    status: str,
    error_detail: str | None,
    options_json: str,
    md_char_count: int,
    markdown_excerpt: str | None,
    created_by: str,
) -> ConversionJob:
    item = ConversionJob(
        original_filename=original_filename,
        stored_pdf_path=stored_pdf_path,
        stored_md_path=stored_md_path,
        pdf_sha256=pdf_sha256,
        engine_name=engine_name,
        status=status,
        error_detail=error_detail,
        options_json=options_json,
        md_char_count=md_char_count,
        markdown_excerpt=markdown_excerpt,
        created_by=created_by,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def list_conversion_jobs(db: Session, *, limit: int = 20) -> list[ConversionJob]:
    stmt = select(ConversionJob).order_by(ConversionJob.created_at.desc()).limit(limit)
    return list(db.execute(stmt).scalars().all())


def get_conversion_job(db: Session, *, job_id: int) -> ConversionJob | None:
    stmt = select(ConversionJob).where(ConversionJob.id == job_id)
    return db.execute(stmt).scalar_one_or_none()


def find_succeeded_job_by_pdf_hash(db: Session, *, pdf_sha256: str) -> ConversionJob | None:
    stmt = (
        select(ConversionJob)
        .where(
            ConversionJob.pdf_sha256 == pdf_sha256,
            ConversionJob.status == "succeeded",
            ConversionJob.stored_md_path.is_not(None),
        )
        .order_by(ConversionJob.created_at.desc())
        .limit(1)
    )
    return db.execute(stmt).scalars().first()
