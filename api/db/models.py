"""
SQLModel table definitions for Connection Maker.
Uses SQLite locally, PostgreSQL on Render — same code, DATABASE_URL switches.
pi_id (slug) is the stable FK across all tables. Never use numeric IDs as FK.
"""

import uuid
from datetime import date, datetime
from enum import Enum
from typing import Any

from sqlmodel import JSON, Column, Field, SQLModel


# ── Enums ─────────────────────────────────────────────────────────────────────


class SourceType(str, Enum):
    pubmed_rss = "pubmed_rss"
    lab_website = "lab_website"
    google_scholar = "google_scholar"
    orcid = "orcid"


class ContentType(str, Enum):
    paper_abstract = "paper_abstract"
    webpage = "webpage"
    profile_bio = "profile_bio"


class JobStatus(str, Enum):
    running = "running"
    success = "success"
    failed = "failed"


# ── pi_personas ────────────────────────────────────────────────────────────────


class PIPersona(SQLModel, table=True):
    __tablename__ = "pi_personas"

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    pi_id: str = Field(index=True, unique=True)
    name: str
    institution: str
    department: str

    research_focus: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    methods: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    keywords: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    current_projects: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    funding_signals: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    collab_openness_score: float = Field(default=0.0)
    paper_count_last_90d: int = Field(default=0)
    raw_papers_snapshot: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSON)
    )
    notes: str = Field(default="")

    # Maps source_type -> ISO datetime string of last scan
    sources_last_scanned: dict[str, str | None] = Field(
        default_factory=dict, sa_column=Column(JSON)
    )

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        arbitrary_types_allowed = True


# ── pi_content_chunks ─────────────────────────────────────────────────────────


class PIContentChunk(SQLModel, table=True):
    __tablename__ = "pi_content_chunks"

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    pi_id: str = Field(index=True)
    source_type: str = Field(index=True)  # SourceType enum value
    source_url: str
    content_type: str  # ContentType enum value
    title: str = Field(default="")
    body: str
    chunk_metadata: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    crawled_at: datetime = Field(default_factory=datetime.utcnow)
    content_hash: str = Field(index=True)  # SHA256 for deduplication

    class Config:
        arbitrary_types_allowed = True


# ── match_scores ──────────────────────────────────────────────────────────────


class MatchScore(SQLModel, table=True):
    __tablename__ = "match_scores"

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    pi_id: str = Field(index=True)
    match_score: int = Field(ge=0, le=100)
    top_services: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    rationale: str = Field(default="")
    email_draft: str = Field(default="")
    priority: str = Field(default="medium")
    next_action: str = Field(default="")
    scored_at: datetime = Field(default_factory=datetime.utcnow)
    model_used: str = Field(default="gpt-4o")
    is_current: bool = Field(default=True, index=True)

    class Config:
        arbitrary_types_allowed = True


# ── cron_run_log ──────────────────────────────────────────────────────────────


class CronRunLog(SQLModel, table=True):
    __tablename__ = "cron_run_log"

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    job_name: str = Field(index=True)
    started_at: datetime = Field(default_factory=datetime.utcnow)
    finished_at: datetime | None = Field(default=None)
    status: str = Field(default=JobStatus.running.value)
    pis_processed: int = Field(default=0)
    new_papers_found: int = Field(default=0)
    error_message: str | None = Field(default=None)


# ── nth_web_pages ─────────────────────────────────────────────────────────────


class NTHWebPage(SQLModel, table=True):
    """
    Cached pages from neurotechhub.wustl.edu and hublink.cloud.
    Used to detect changes between crawl runs and update nth_persona.json.
    """

    __tablename__ = "nth_web_pages"

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    url: str = Field(index=True, unique=True)
    domain: str = Field(index=True)  # "neurotechhub" | "hublink"
    title: str = Field(default="")
    markdown: str = Field(default="")
    content_hash: str = Field(index=True)  # SHA256 of markdown for change detection
    last_crawled_at: datetime = Field(default_factory=datetime.utcnow)
    last_changed_at: datetime = Field(default_factory=datetime.utcnow)


# ── newsletters ───────────────────────────────────────────────────────────────


class Newsletter(SQLModel, table=True):
    __tablename__ = "newsletters"

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    week_of: date
    html_content: str
    top_matches: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSON)
    )
    sent_at: datetime | None = Field(default=None)
    generated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        arbitrary_types_allowed = True
