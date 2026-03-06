"""Initial schema: tasks, download_records, convert_records.

Revision ID: 20260302_0001
Revises:
Create Date: 2026-03-02

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20260302_0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "tasks",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("task_type", sa.String(64), nullable=False, index=True),
        sa.Column("status", sa.String(32), nullable=False, index=True),
        sa.Column("payload_json", sa.Text, nullable=False, server_default="{}"),
        sa.Column("result_json", sa.Text, nullable=False, server_default="{}"),
        sa.Column("log_text", sa.Text, nullable=False, server_default=""),
        sa.Column("error", sa.Text, nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("started_at", sa.DateTime, nullable=True),
        sa.Column("finished_at", sa.DateTime, nullable=True),
        sa.Column("updated_at", sa.DateTime, nullable=False),
    )

    op.create_table(
        "download_records",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("doi", sa.String(512), nullable=False, index=True),
        sa.Column("provider", sa.String(64), nullable=False),
        sa.Column("content_type", sa.String(32), nullable=False),
        sa.Column("file_path", sa.Text, nullable=True),
        sa.Column("status", sa.String(32), nullable=False, index=True),
        sa.Column("error", sa.Text, nullable=False, server_default=""),
        sa.Column("task_id", sa.String(64), nullable=True, index=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )

    op.create_table(
        "convert_records",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("source_file", sa.Text, nullable=False),
        sa.Column("parser", sa.String(64), nullable=True),
        sa.Column("output_format", sa.String(16), nullable=False, server_default="json"),
        sa.Column("output_files", sa.Text, nullable=False, server_default=""),
        sa.Column("status", sa.String(32), nullable=False, index=True),
        sa.Column("error", sa.Text, nullable=False, server_default=""),
        sa.Column("task_id", sa.String(64), nullable=True, index=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("convert_records")
    op.drop_table("download_records")
    op.drop_table("tasks")
