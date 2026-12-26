"""Tables. Mirrors the Postgres schema from the design doc; runs on SQLite for the MVP."""
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _now():
    return datetime.now(timezone.utc)


class Source(Base):
    __tablename__ = "source"
    source_id: Mapped[str] = mapped_column(String, primary_key=True)
    kind: Mapped[str] = mapped_column(String)
    layer: Mapped[str] = mapped_column(String)  # advocate | counter | primary | neutral
    title: Mapped[str] = mapped_column(Text)
    authors: Mapped[list] = mapped_column(JSON, default=list)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    doi: Mapped[str | None] = mapped_column(String, nullable=True)
    url: Mapped[str | None] = mapped_column(String, nullable=True)
    license: Mapped[str] = mapped_column(String, default="metadata_only")
    provenance_status: Mapped[str] = mapped_column(String, default="unverified")
    provenance_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    provenance_evidence: Mapped[list] = mapped_column(JSON, default=list)
    needs_verification: Mapped[bool] = mapped_column(Boolean, default=False)
    external_ids: Mapped[dict | None] = mapped_column(JSON, default=dict, nullable=True)
    is_retracted: Mapped[bool | None] = mapped_column(Boolean, default=False, nullable=True)
    cited_by_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verify_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class Claim(Base):
    __tablename__ = "claim"
    claim_id: Mapped[str] = mapped_column(String, primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    claim_type: Mapped[str] = mapped_column(String)
    originator: Mapped[str | None] = mapped_column(String, nullable=True)
    origin_ref: Mapped[str | None] = mapped_column(String, nullable=True)
    cluster: Mapped[str] = mapped_column(String, default="Your claims")
    stance: Mapped[str | None] = mapped_column(String, default="unclassified", nullable=True)  # alternative | orthodox | neutral
    topic: Mapped[str | None] = mapped_column(String, nullable=True)
    created_by: Mapped[str] = mapped_column(String, default="user")  # gold | user
    embedding: Mapped[list | None] = mapped_column(JSON, nullable=True)
    embed_model: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class EvidenceItem(Base):
    __tablename__ = "evidence_item"
    evidence_id: Mapped[str] = mapped_column(String, primary_key=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claim.claim_id"))
    source_id: Mapped[str] = mapped_column(ForeignKey("source.source_id"))
    stance: Mapped[str] = mapped_column(String)  # supports | refutes | qualifies | context
    tier: Mapped[int] = mapped_column(Integer)
    evidence_type: Mapped[str | None] = mapped_column(String, nullable=True)
    summary: Mapped[str] = mapped_column(Text)
    quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    locator: Mapped[str | None] = mapped_column(String, nullable=True)
    checks: Mapped[dict] = mapped_column(JSON, default=dict)
    origin: Mapped[str | None] = mapped_column(String, nullable=True)  # gold | manual | openalex | citation | factcheck


class Verdict(Base):
    __tablename__ = "verdict"
    __table_args__ = (UniqueConstraint("claim_id", "version"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claim.claim_id"))
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String)  # graded | needs_review | needs_evidence
    grade: Mapped[str | None] = mapped_column(String, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    rationale: Mapped[list] = mapped_column(JSON, default=list)  # [{"sentence", "cites"}]
    would_change_if: Mapped[str] = mapped_column(Text, default="")
    open_questions: Mapped[list] = mapped_column(JSON, default=list)
    cited_evidence: Mapped[list] = mapped_column(JSON, default=list)
    advocate: Mapped[list] = mapped_column(JSON, default=list)
    critic: Mapped[list] = mapped_column(JSON, default=list)
    stances: Mapped[dict] = mapped_column(JSON, default=dict)
    notes: Mapped[list] = mapped_column(JSON, default=list)
    jury: Mapped[list | None] = mapped_column(JSON, default=list, nullable=True)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    judged_by: Mapped[str] = mapped_column(String)
    judged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Edge(Base):
    __tablename__ = "edge"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    src: Mapped[str] = mapped_column(String, index=True)
    dst: Mapped[str] = mapped_column(String, index=True)
    rel: Mapped[str] = mapped_column(String)
    weight: Mapped[float | None] = mapped_column(Float, nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")


class Chunk(Base):
    __tablename__ = "chunk"
    chunk_id: Mapped[str] = mapped_column(String, primary_key=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("source.source_id"))
    evidence_id: Mapped[str | None] = mapped_column(String, nullable=True)
    layer: Mapped[str] = mapped_column(String)
    text: Mapped[str] = mapped_column(Text)
    locator: Mapped[str | None] = mapped_column(String, nullable=True)
    embedding: Mapped[list | None] = mapped_column(JSON, nullable=True)
    embed_model: Mapped[str | None] = mapped_column(String, nullable=True)


class LexiconEntry(Base):
    __tablename__ = "lexicon"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    esoteric: Mapped[str] = mapped_column(String)
    modern: Mapped[str] = mapped_column(String)
    is_real_science: Mapped[str] = mapped_column(String)
    fit: Mapped[float] = mapped_column(Float)
    edge_type: Mapped[str] = mapped_column(String)
    overstatement_risk: Mapped[str] = mapped_column(String)
    note: Mapped[str] = mapped_column(Text, default="")


class Anomaly(Base):
    """An observation that challenges a standard account, kept on file whatever its current explanation."""
    __tablename__ = "anomaly"
    anomaly_id: Mapped[str] = mapped_column(String, primary_key=True)
    title: Mapped[str] = mapped_column(String)
    field: Mapped[str | None] = mapped_column(String, nullable=True)
    observation: Mapped[str] = mapped_column(Text)
    why_it_matters: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String, default="open")
    status_note: Mapped[str] = mapped_column(Text, default="")
    standard_explanations: Mapped[list] = mapped_column(JSON, default=list)
    alternative_explanations: Mapped[list] = mapped_column(JSON, default=list)
    would_settle: Mapped[str] = mapped_column(Text, default="")
    claim_ids: Mapped[list] = mapped_column(JSON, default=list)
    source_ids: Mapped[list] = mapped_column(JSON, default=list)
    checks: Mapped[list] = mapped_column(JSON, default=list)
    history: Mapped[list] = mapped_column(JSON, default=list)  # [{"at", "status", "note"}]
    created_by: Mapped[str] = mapped_column(String, default="user")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class GoldSnapshot(Base):
    """The gold set as last shipped to this database, so a sync can tell a shipped value from the owner's edit."""
    __tablename__ = "gold_snapshot"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    taken_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Analysis(Base):
    """Output filed by an agent skill (or pasted from one) about a claim or anomaly. Context, never a verdict."""
    __tablename__ = "analysis"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    skill: Mapped[str] = mapped_column(String, index=True)
    claim_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    anomaly_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    site_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)  # a site or object in the gazetteer
    title: Mapped[str] = mapped_column(String, default="")
    report: Mapped[str] = mapped_column(Text, default="")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    engine_checks: Mapped[list] = mapped_column(JSON, default=list)
    issues: Mapped[list] = mapped_column(JSON, default=list)
    produced_by: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Site(Base):
    """A place in the site gazetteer: a megalith, monument or any archaeological site, merged from every source that
    records it (curated research, Wikidata, OpenStreetMap, files, people and skills). Never deleted by a refresh."""
    __tablename__ = "site"
    site_id: Mapped[str] = mapped_column(String, primary_key=True)
    category: Mapped[str] = mapped_column(String, default="site", index=True)  # "site" (a place) or "object" (an artefact, tool, device, text)
    name: Mapped[str] = mapped_column(String, default="")
    alt_names: Mapped[list] = mapped_column(JSON, default=list)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True, index=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True, index=True)
    coords_from: Mapped[str | None] = mapped_column(String, nullable=True)  # the source the name and position came from
    country: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    kinds: Mapped[list] = mapped_column(JSON, default=list)
    kind: Mapped[str] = mapped_column(String, default="megalith", index=True)  # the main kind, for filtering
    megalithic: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    status: Mapped[str] = mapped_column(String, default="recorded", index=True)
    mainstream_date: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    date_from: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)  # astronomical years
    date_to: Mapped[int | None] = mapped_column(Integer, nullable=True)
    alternative_dates: Mapped[list] = mapped_column(JSON, default=list)
    mainstream_reading: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # what it is or does, mainly for objects
    alternative_readings: Mapped[list] = mapped_column(JSON, default=list)
    material: Mapped[str | None] = mapped_column(String, nullable=True)
    found_at: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # {"place", "lat", "lon", "year_found", "how", "source"}
    held_at: Mapped[str | None] = mapped_column(String, nullable=True)
    orientations: Mapped[list] = mapped_column(JSON, default=list)
    orientation_count: Mapped[int] = mapped_column(Integer, default=0, index=True)
    periods: Mapped[list] = mapped_column(JSON, default=list)
    heritage: Mapped[list] = mapped_column(JSON, default=list)
    external_ids: Mapped[dict] = mapped_column(JSON, default=dict)
    sources: Mapped[list] = mapped_column(JSON, default=list)  # [{"origin", "record", "url", "license", "first_seen", "last_seen"}]
    notes: Mapped[str] = mapped_column(Text, default="")
    curated: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    claim_ids: Mapped[list] = mapped_column(JSON, default=list)
    anomaly_ids: Mapped[list] = mapped_column(JSON, default=list)
    search_text: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[str] = mapped_column(String, default="import")
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class SiteKey(Base):
    """Identifiers that point at a site (wd:Q123, osm:n456, user:<hash>), so later imports find the same place."""
    __tablename__ = "site_key"
    key: Mapped[str] = mapped_column(String, primary_key=True)
    site_id: Mapped[str] = mapped_column(String, index=True)


class SiteImport(Base):
    """One import or refresh run, with what it added."""
    __tablename__ = "site_import"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String, index=True)
    scope: Mapped[str] = mapped_column(String, default="megalithic")
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String, default="running")
    records: Mapped[int] = mapped_column(Integer, default=0)
    added: Mapped[int] = mapped_column(Integer, default=0)
    updated: Mapped[int] = mapped_column(Integer, default=0)
    new_site_ids: Mapped[list] = mapped_column(JSON, default=list)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Subject(Base):
    """A saved subject: what the archive and the outside world held on a place or topic when it was researched,
    re-checked on a schedule when watched so new papers, books and records stand out."""
    __tablename__ = "subject"
    subject_id: Mapped[str] = mapped_column(String, primary_key=True)
    query: Mapped[str] = mapped_column(String)
    qid: Mapped[str | None] = mapped_column(String, nullable=True)
    title: Mapped[str] = mapped_column(String, default="")
    snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    new_items: Mapped[list] = mapped_column(JSON, default=list)  # ids of outside items first seen at the last check
    watch: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
