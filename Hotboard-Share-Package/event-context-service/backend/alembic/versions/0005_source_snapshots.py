"""articles/events/sources/manual_sources: snapshot_url

Revision ID: 0005
Revises: 0004
Create Date: 2026-08-24

只保存新闻网页公开缩略图 URL，用于 Web 与 ADP Widget 的可选快照展示。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for table in ("articles", "events", "sources", "manual_sources"):
        with op.batch_alter_table(table) as batch_op:
            batch_op.add_column(sa.Column("snapshot_url", sa.Text(), nullable=True))


def downgrade() -> None:
    for table in ("manual_sources", "sources", "events", "articles"):
        with op.batch_alter_table(table) as batch_op:
            batch_op.drop_column("snapshot_url")
