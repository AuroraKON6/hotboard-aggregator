"""phase 2: sources, evidence, extractions, relations, story links

Revision ID: 0002
Revises: 0001
Create Date: 2026-08-24

第二阶段：事件检索、聚类与关系分析所需表；并为 events 增加 job_id 溯源字段。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "sources",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("url_key", sa.String(length=64), nullable=True),
        sa.Column("published_at", sa.DateTime(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("is_duplicate", sa.Boolean(), nullable=False),
        sa.Column("article_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["job_id"], ["analysis_jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["article_id"], ["articles.id"], ondelete="SET NULL"),
    )
    op.create_index(op.f("ix_sources_job_id"), "sources", ["job_id"])
    op.create_index(op.f("ix_sources_url_key"), "sources", ["url_key"])

    op.create_table(
        "source_evidence",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("snippet", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["job_id"], ["analysis_jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"], ondelete="CASCADE"),
    )
    op.create_index(op.f("ix_source_evidence_job_id"), "source_evidence", ["job_id"])
    op.create_index(op.f("ix_source_evidence_source_id"), "source_evidence", ["source_id"])

    op.create_table(
        "article_extractions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=False),
        sa.Column("people", sa.JSON(), nullable=True),
        sa.Column("organizations", sa.JSON(), nullable=True),
        sa.Column("locations", sa.JSON(), nullable=True),
        sa.Column("core_action", sa.Text(), nullable=True),
        sa.Column("event_time", sa.DateTime(), nullable=True),
        sa.Column("event_time_text", sa.String(length=64), nullable=True),
        sa.Column("published_at", sa.DateTime(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("model", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["job_id"], ["analysis_jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"], ondelete="CASCADE"),
    )
    op.create_index(op.f("ix_article_extractions_job_id"), "article_extractions", ["job_id"])
    op.create_index(op.f("ix_article_extractions_source_id"), "article_extractions", ["source_id"])

    op.create_table(
        "article_candidate_relations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("source_a_id", sa.Integer(), nullable=False),
        sa.Column("source_b_id", sa.Integer(), nullable=False),
        sa.Column("link_type", sa.String(length=24), nullable=False),
        sa.Column("relation_type", sa.String(length=24), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("temporal_order", sa.String(length=16), nullable=False),
        sa.Column("original_relation_type", sa.String(length=24), nullable=True),
        sa.Column("downgrade_reason", sa.String(length=64), nullable=True),
        sa.Column("merged", sa.Boolean(), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_id", "source_a_id", "source_b_id", name="uq_job_pair"),
        sa.ForeignKeyConstraint(["job_id"], ["analysis_jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_a_id"], ["sources.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_b_id"], ["sources.id"], ondelete="CASCADE"),
    )
    op.create_index(op.f("ix_article_candidate_relations_job_id"), "article_candidate_relations", ["job_id"])
    op.create_index(op.f("ix_article_candidate_relations_source_a_id"), "article_candidate_relations", ["source_a_id"])
    op.create_index(op.f("ix_article_candidate_relations_source_b_id"), "article_candidate_relations", ["source_b_id"])

    op.create_table(
        "story_event_links",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("event_id", sa.Integer(), nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=False),
        sa.Column("relation_type", sa.String(length=24), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id", "source_id", name="uq_event_source"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"], ondelete="CASCADE"),
    )
    op.create_index(op.f("ix_story_event_links_event_id"), "story_event_links", ["event_id"])
    op.create_index(op.f("ix_story_event_links_source_id"), "story_event_links", ["source_id"])

    with op.batch_alter_table("events") as batch_op:
        batch_op.add_column(sa.Column("job_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key("fk_events_job_id", "analysis_jobs", ["job_id"], ["id"], ondelete="SET NULL")
        batch_op.create_index(op.f("ix_events_job_id"), ["job_id"])


def downgrade() -> None:
    with op.batch_alter_table("events") as batch_op:
        batch_op.drop_index(op.f("ix_events_job_id"))
        batch_op.drop_constraint("fk_events_job_id", type_="foreignkey")
        batch_op.drop_column("job_id")
    op.drop_table("story_event_links")
    op.drop_table("article_candidate_relations")
    op.drop_table("article_extractions")
    op.drop_table("source_evidence")
    op.drop_table("sources")
