"""add_pdf_hash_cache

Revision ID: 202603100002
Revises: 202603100001
Create Date: 2026-03-10 00:30:00+00:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "202603100002"
down_revision = "202603100001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conversion_jobs", sa.Column("pdf_sha256", sa.String(length=64), nullable=True))
    op.create_index("ix_conversion_jobs_pdf_sha256", "conversion_jobs", ["pdf_sha256"], unique=False)
    op.create_index(
        "uq_conversion_jobs_pdf_sha256_succeeded",
        "conversion_jobs",
        ["pdf_sha256"],
        unique=True,
        sqlite_where=sa.text("status = 'succeeded' AND pdf_sha256 IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_conversion_jobs_pdf_sha256_succeeded", table_name="conversion_jobs")
    op.drop_index("ix_conversion_jobs_pdf_sha256", table_name="conversion_jobs")
    op.drop_column("conversion_jobs", "pdf_sha256")
