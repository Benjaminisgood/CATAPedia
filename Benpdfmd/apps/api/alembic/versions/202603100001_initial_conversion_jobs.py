"""initial_conversion_jobs

Revision ID: 202603100001
Revises:
Create Date: 2026-03-10 00:00:00+00:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "202603100001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "conversion_jobs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("stored_pdf_path", sa.String(length=800), nullable=False),
        sa.Column("stored_md_path", sa.String(length=800), nullable=True),
        sa.Column("engine_name", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="succeeded"),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column("options_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("md_char_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("markdown_excerpt", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(length=80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversion_jobs")),
    )


def downgrade() -> None:
    op.drop_table("conversion_jobs")
