"""FastAPI service. Run with: uvicorn app.main:create_app --factory --port 8765"""
import asyncio
import csv
import io
import ipaddress
import itertools
import json
import logging
import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import dotenv_values
from fastapi import Depends, FastAPI, HTTPException, Path as PathParam, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from typing import Annotated, Literal

import re
from xml.etree.ElementTree import ParseError as ET_ParseError

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

DOI_RE = re.compile(r"^10\.\d{4,9}/[^\s?#]+$")


def _check_url(v):
    if v and not re.match(r"^https?://", v.strip(), re.I):
        raise ValueError("Links must start with http:// or https://")
    return v.strip() if v else v


def _check_doi(v):
    if v:
        v = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", v.strip(), flags=re.I)
        if not DOI_RE.match(v):
            raise ValueError("A DOI looks like 10.1234/abc.5, with no spaces, ? or #")
    return v or None


def _check_json(v):
    """Free-form values must survive being stored and sent back: no broken characters, no NaN or Infinity."""
    try:
        json.dumps(v, ensure_ascii=False, allow_nan=False).encode()
    except (ValueError, RecursionError):
        raise ValueError("This holds characters or numbers that can't be stored") from None
    return v


# A length limit also makes pydantic refuse broken characters (lone surrogates), which could be saved but not read back.
Line = Annotated[str, Field(max_length=4000)]
MAX_ROW = 2**63 - 1
YearFilter = Annotated[int | None, Query(ge=-20_000_000_000, le=20_000_000_000)]
MAX_BODY = 60_000_000  # bytes; the largest file import, with room for escaping

BACKEND_DIR = Path(__file__).resolve().parents[1]
FRONTEND_DIR = BACKEND_DIR.parent / "frontend"
GOLD_PATH = BACKEND_DIR / "seed" / "gold_set.json"
log = logging.getLogger("truth_decoder")
_from_env_file: dict = {}  # what backend/.env supplied, so a key taken out of it can be dropped again


def read_env(path: Path) -> dict:
    """backend/.env as a dict. Windows tools may save it as UTF-16; that is read too."""
    if not path.exists():
        return {}
    with path.open("rb") as f:
        encoding = "utf-16" if f.read(2) in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    try:
        return dict(dotenv_values(path, encoding=encoding))
    except UnicodeDecodeError:
        raise ValueError("backend/.env can't be read. Save it again as plain text (UTF-8).") from None


def load_env(again: bool = False) -> None:
    """Take settings from backend/.env. At the start the computer's own variables win. When read again, only API keys
    count: the file's win, but a blank or removed line only clears one that came from the file."""
    values = read_env(BACKEND_DIR / ".env")
    if again:
        values = {k: "" for k in _from_env_file} | values
    for k, v in values.items():
        if again and not k.endswith("_API_KEY"):
            continue
        if again and not v:
            if k in _from_env_file and os.environ.get(k) == _from_env_file.pop(k):
                os.environ[k] = ""
        elif v is not None and (again or k not in os.environ):
            os.environ[k] = v
        if v and os.environ.get(k) == v:
            _from_env_file[k] = v


try:
    load_env()
except ValueError as e:
    raise SystemExit(str(e)) from None

from app.config import Settings  # noqa: E402
from app.db import init_db, make_engine, make_session_factory  # noqa: E402
from app.embed import HashEmbedder  # noqa: E402
from app.llm import FakeLLM, LLMUnavailable  # noqa: E402
from app.providers import (PRESETS, PROVIDERS, ROLES, ModelRouter, RoutedEmbedder, apply_preset, key_status,  # noqa: E402
                           load_config, merge_config, save_config, validate_config, warnings)
from app.models import Chunk, Claim, Edge, EvidenceItem, LexiconEntry, SiteImport, Source, Verdict  # noqa: E402
from app.pipeline.adjudicate import adjudicate, verdict_to_dict  # noqa: E402
from app.pipeline.extract import extract_claims  # noqa: E402
from app.pipeline.retrieve import retrieve  # noqa: E402
from app.pipeline.trace import latest_graded, trace_claim  # noqa: E402
from app.seed import load_gold, seed  # noqa: E402
from app.evidence import EvidenceError, add_evidence  # noqa: E402
from app.llm import LLMResponseError  # noqa: E402
from app.pipeline.scout import assess, mark_on_file, scout  # noqa: E402
from app.scholarly import Scholarly, ScholarlyError  # noqa: E402
from app.verify import verify_sources  # noqa: E402
from app.export import archive_dossier, claim_dossier  # noqa: E402
from app.rivals import head_to_head, latest_verdicts, rivals, shown_grade, standing  # noqa: E402
from app import anomalies as ledger  # noqa: E402
from app import sky  # noqa: E402
from app import deeptime, starcat  # noqa: E402
from app import skills as skillbook  # noqa: E402
from app import sites as gazetteer  # noqa: E402
from app import site_sources  # noqa: E402
from app import search as finder  # noqa: E402
from app import erosion, library, materials, measurements  # noqa: E402
from app import subject_sources  # noqa: E402

AnomalyStatus = Literal["open", "disputed_observation", "partially_explained", "explained", "overturned_consensus"]
Ids = list[Line]


class AnalysisIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    skill: Literal[tuple(skillbook.FILING_SKILLS)]  # type: ignore[valid-type]
    claim_id: str | None = Field(default=None, max_length=120)
    anomaly_id: str | None = Field(default=None, max_length=120)
    site_id: str | None = Field(default=None, max_length=120)
    title: str | None = Field(default=None, max_length=200)
    text: str | None = Field(default=None, max_length=120000)
    payload: dict | None = None
    produced_by: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def _something(self):
        if not (self.text or self.payload):
            raise ValueError("Give the skill's output as text, payload or both.")
        return self


class AnomalyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=3, max_length=200)
    field: str | None = Field(default=None, max_length=80)
    observation: str = Field(min_length=10, max_length=4000)
    why_it_matters: str = Field(default="", max_length=4000)
    status: AnomalyStatus = "open"
    status_note: str = Field(default="", max_length=4000)
    standard_explanations: list[Line] = Field(default_factory=list, max_length=20)
    alternative_explanations: list[Line] = Field(default_factory=list, max_length=20)
    would_settle: str = Field(default="", max_length=2000)
    claim_ids: Ids = Field(default_factory=list, max_length=40)
    source_ids: Ids = Field(default_factory=list, max_length=60)


class AnomalyPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, min_length=3, max_length=200)
    field: str | None = Field(default=None, max_length=80)
    observation: str | None = Field(default=None, min_length=10, max_length=4000)
    why_it_matters: str | None = Field(default=None, max_length=4000)
    status: AnomalyStatus | None = None
    status_note: str | None = Field(default=None, max_length=4000)
    standard_explanations: list[Line] | None = Field(default=None, max_length=20)
    alternative_explanations: list[Line] | None = Field(default=None, max_length=20)
    would_settle: str | None = Field(default=None, max_length=2000)
    claim_ids: Ids | None = Field(default=None, max_length=40)
    source_ids: Ids | None = Field(default=None, max_length=60)
    note: str | None = Field(default=None, max_length=1000)


Year = Field(ge=sky.MIN_YEAR, le=sky.MAX_YEAR)
Lat = Field(ge=-89, le=89)


def _within(low: float, high: float, words: str, above: bool = False):
    """A number between two limits, refused in plain words. `above` leaves out the lower limit itself."""
    def check(v: float) -> float:
        if not (low < v <= high if above else low <= v <= high):  # also refuses NaN
            raise ValueError(words)
        return v
    return AfterValidator(check)


Years = Annotated[float, _within(erosion.OLDEST, erosion.NOW, f"dates run from 100,000 BC to AD {erosion.NOW}")]
Share = Annotated[float, _within(0, 1, "a share is between 0 and 100%")]
Rain = Annotated[float, _within(0, 20_000, "rain is between 0 and 20,000 mm a year")]
Rate = Annotated[float, _within(0, 100_000, "a rate is above 0 and at most 100,000 mm in 1,000 years", above=True)]
Loss = Annotated[float, _within(erosion.SMALLEST_LOSS, 1e6, f"a loss is above 0: at least {erosion.SMALLEST_LOSS} and at most 1,000,000 mm")]


class WearSpan(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    from_: Years = Field(alias="from")
    to: Years


class RainSpan(WearSpan):
    low: Rain
    typical: Rain
    high: Rain


class OpenSpan(WearSpan):
    low: Share
    high: Share


class WearStart(BaseModel):
    year: Years
    label: str | None = Field(default=None, max_length=120)
    side: Literal["alternative", "mainstream"] | None = None


class ErosionIn(BaseModel):
    """How much weather takes from a stone. Years BC are negative."""
    stone: str | None = Field(default=None, max_length=200)
    rate_class: Literal["carbonate", "soft_limestone", "sandstone", "hard_igneous", "tuff"] | None = None
    rate: tuple[Rate, Rate] | None = None
    region: str | None = Field(default=None, max_length=60)
    rain: list[RainSpan] = Field(default_factory=list, max_length=40)
    exposure: list[OpenSpan] = Field(default_factory=list, max_length=40)
    starts: list[WearStart]
    measured_mm: tuple[Loss, Loss] | None = None
    trial_mm: list[Loss] = Field(default_factory=list, max_length=6)
    process: Literal["any", "rain"] = "any"
    runoff: Annotated[float, _within(0.01, 10_000, "rain gathered from uphill is between 0.01 and 10,000 times the rain that falls")] = 1
    buried_share: Share = 0
    end_year: Years = erosion.NOW
    try_from: Years | None = None
    try_to: Years | None = None

    @field_validator("starts")
    @classmethod
    def _some_dates(cls, v):
        if not 1 <= len(v) <= 12:
            raise ValueError("give between 1 and 12 starting dates")
        return v


class SkyBody(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)


class SkyIn(SkyBody):
    lat: float = Lat
    year: float = Year
    horizon_alt: float = Field(default=0.0, ge=-2, le=30)
    refraction: bool = True
    stars: list[Line] | None = Field(default=None, max_length=60)
    catalogue: Literal["classic", "full"] | None = None
    mag_limit: float = Field(default=5.0, le=6.5)
    limit: int = Field(default=250, ge=1, le=2000)


class SkyWhenIn(SkyBody):
    star: Line
    lat: float = Lat
    quantity: Literal["rising_azimuth", "meridian_altitude", "declination"] = "meridian_altitude"
    target: float = Field(ge=-90, le=360)
    side: Literal["auto", "north", "south"] = "auto"
    culmination: Literal["any", "upper", "lower"] = "any"
    from_year: float = Field(default=-13000, ge=sky.MIN_YEAR, le=sky.MAX_YEAR)
    to_year: float = Field(default=2000, ge=sky.MIN_YEAR, le=sky.MAX_YEAR)
    horizon_alt: float = Field(default=0.0, ge=-2, le=30)
    catalogue: Literal["classic", "full"] | None = None


class SkyMatchIn(SkyBody):
    lat: float = Lat
    year: float = Year
    quantity: Literal["rising_azimuth", "meridian_altitude"] = "rising_azimuth"
    value: float = Field(ge=-90, le=360)
    tolerance: float = Field(default=1.0, gt=0, le=10)
    side: Literal["auto", "north", "south"] = "south"
    horizon_alt: float = Field(default=0.0, ge=-2, le=30)
    max_vmag: float | None = Field(default=None, le=7)
    catalogue: Literal["classic", "full"] | None = None


class AlignmentTarget(SkyBody):
    label: str | None = Field(default=None, max_length=120)
    star: Line
    value: float = Field(ge=-90, le=360)
    quantity: Literal["rising_azimuth", "meridian_altitude"] = "meridian_altitude"
    side: Literal["auto", "north", "south"] = "auto"


class AlignmentIn(SkyBody):
    site: dict
    tolerance: float = Field(default=1.0, gt=0, le=10)
    years: list[float] = Field(default_factory=list, max_length=6)
    from_year: float = Field(default=-13000, ge=sky.MIN_YEAR, le=sky.MAX_YEAR)
    to_year: float = Field(default=2000, ge=sky.MIN_YEAR, le=sky.MAX_YEAR)
    targets: list[AlignmentTarget] = Field(min_length=1, max_length=8)
    catalogue: Literal["classic", "full"] | None = None

    @field_validator("site")
    @classmethod
    def _site(cls, v):
        lat = v.get("lat") if isinstance(v, dict) else None
        if not isinstance(lat, (int, float)) or not -89 <= lat <= 89:
            raise ValueError("site needs a latitude between -89 and 89")
        return {"name": str(v.get("name", ""))[:120], "lat": float(lat), "lon": _check_json(v.get("lon"))}


SiteKind = Literal[tuple(gazetteer.KINDS)]  # type: ignore[valid-type]
SiteStatus = Literal[tuple(gazetteer.STATUSES)]  # type: ignore[valid-type]


class SiteRef(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    url: str | None = Field(default=None, max_length=1000)
    _url = field_validator("url")(classmethod(lambda cls, v: _check_url(v)))


class SiteDateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    from_: Line | int | None = Field(default=None, alias="from")
    to: Line | int | None = None
    basis: str = Field(default="", max_length=600)
    proposed_by: str | None = Field(default=None, max_length=200)
    source: SiteRef | None = None

    def plain(self):
        return {"from": self.from_, "to": self.to, "basis": self.basis, "proposed_by": self.proposed_by,
                "source": self.source.model_dump() if self.source else None}


class SiteReadingIn(BaseModel):
    """What an object is or does, as one account gives it."""
    model_config = ConfigDict(extra="forbid")
    summary: str = Field(min_length=3, max_length=1500)
    proposed_by: str | None = Field(default=None, max_length=200)
    source: SiteRef | None = None

    def plain(self):
        return {"summary": self.summary, "proposed_by": self.proposed_by, "source": self.source.model_dump() if self.source else None}


class SiteFoundIn(BaseModel):
    """Where and how an object was found."""
    model_config = ConfigDict(extra="forbid")
    place: str | None = Field(default=None, max_length=300)
    how: str | None = Field(default=None, max_length=600)
    year_found: int | None = Field(default=None, ge=-100000, le=2100)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    source: SiteRef | None = None

    def plain(self):
        return {**self.model_dump(exclude={"source"}), "source": self.source.model_dump() if self.source else None}


class SiteOrientationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    feature: str = Field(default="", max_length=200)
    azimuth_deg: float | None = Field(default=None, ge=0, lt=360)
    horizon_altitude_deg: float | None = Field(default=None, ge=-2, le=30)
    claimed_target: str = Field(default="", max_length=300)
    source: SiteRef | None = None


class SiteIn(BaseModel):
    """A site (needs a position) or an object (artefact, tool, device or text; a find spot is optional)."""
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=200)
    category: Literal["site", "object"] = "site"
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    alt_names: list[Line] = Field(default_factory=list, max_length=20)
    country: str | None = Field(default=None, max_length=80)
    kinds: list[SiteKind] | None = Field(default=None, max_length=8)
    megalithic: bool | None = None
    material: str | None = Field(default=None, max_length=200)
    held_at: str | None = Field(default=None, max_length=200)
    found_at: SiteFoundIn | None = None
    mainstream_reading: SiteReadingIn | None = None
    alternative_readings: list[SiteReadingIn] = Field(default_factory=list, max_length=20)
    status: SiteStatus = "reported"
    mainstream_date: SiteDateIn | None = None
    alternative_dates: list[SiteDateIn] = Field(default_factory=list, max_length=20)
    orientations: list[SiteOrientationIn] = Field(default_factory=list, max_length=30)
    notes: str = Field(default="", max_length=2000)
    wikidata: str | None = Field(default=None, pattern=r"^Q\d+$")
    source: SiteRef | None = None
    origin: Literal["user", "skill"] = "user"
    added_by: str | None = Field(default=None, max_length=120)

    def record(self):
        obj = self.category == "object"
        return {"name": self.name, "category": self.category, "lat": self.lat, "lon": self.lon, "alt_names": self.alt_names,
                "country": self.country, "kinds": list(self.kinds or (["artefact"] if obj else ["megalith"])),
                "megalithic": (not obj) if self.megalithic is None else self.megalithic, "status": self.status,
                "material": self.material, "held_at": self.held_at, "found_at": self.found_at.plain() if self.found_at else None,
                "mainstream_reading": self.mainstream_reading.plain() if self.mainstream_reading else None,
                "alternative_readings": [r.plain() for r in self.alternative_readings],
                "mainstream_date": self.mainstream_date.plain() if self.mainstream_date else None,
                "alternative_dates": [d.plain() for d in self.alternative_dates],
                "orientations": [o.model_dump() for o in self.orientations], "notes": self.notes,
                "keys": [f"wd:{self.wikidata}"] if self.wikidata else [],
                "source": {"record": self.added_by or self.origin, "url": (self.source.url if self.source else "") or "",
                           "name": (self.source.title if self.source else "") or ""}}


class SiteAdditionsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: SiteStatus | None = None
    mainstream_date: SiteDateIn | None = None
    alternative_dates: list[SiteDateIn] = Field(default_factory=list, max_length=20)
    mainstream_reading: SiteReadingIn | None = None
    alternative_readings: list[SiteReadingIn] = Field(default_factory=list, max_length=20)
    found_at: SiteFoundIn | None = None
    material: str | None = Field(default=None, max_length=200)
    held_at: str | None = Field(default=None, max_length=200)
    orientations: list[SiteOrientationIn] = Field(default_factory=list, max_length=30)
    notes: str = Field(default="", max_length=2000)
    origin: Literal["user", "skill"] = "user"
    added_by: str | None = Field(default=None, max_length=120)
    source: SiteRef | None = None


class SubjectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=2, max_length=200)
    qid: str | None = Field(default=None, pattern=r"^Q\d+$")
    title: str | None = Field(default=None, max_length=200)
    notes: str = Field(default="", max_length=4000)
    watch: bool = True


class SubjectPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=4000)
    watch: bool | None = None


class SiteImportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: Literal["wikidata", "osm", "wikidata_objects"]
    scope: Literal["megalithic", "archaeological"] = "megalithic"
    country_qid: str | None = Field(default=None, pattern=r"^Q\d+$")
    bbox: list[float] | None = Field(default=None, min_length=4, max_length=4)

    @field_validator("bbox")
    @classmethod
    def _bbox(cls, v):
        if v and not (-90 <= v[0] < v[2] <= 90 and -180 <= v[1] < v[3] <= 180):
            raise ValueError("bbox is [south, west, north, east] in degrees")
        return v


class SiteFileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    filename: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=25_000_000)


class SourceIn(BaseModel):
    title: str = Field(min_length=3, max_length=500)
    authors: list[Line] = []
    year: int | None = Field(default=None, ge=-3000, le=2100)
    doi: str | None = Field(default=None, max_length=200)
    url: str | None = Field(default=None, max_length=1000)
    kind: Line = "peer_review"
    layer: Line = "neutral"
    is_retracted: bool = False
    cited_by_count: int | None = Field(default=None, ge=0, le=10**12)
    external_ids: dict = {}

    _url = field_validator("url")(classmethod(lambda cls, v: _check_url(v)))
    _doi = field_validator("doi")(classmethod(lambda cls, v: _check_doi(v)))
    _ids = field_validator("external_ids")(classmethod(lambda cls, v: _check_json(v)))


class CandidateIn(BaseModel):
    """A search result sent back for assessment. Bounded so it can't flood a model prompt."""
    model_config = ConfigDict(extra="ignore")
    title: str = Field(min_length=1, max_length=500)
    venue: str | None = Field(default=None, max_length=300)
    year: int | None = None
    kind: str | None = Field(default=None, max_length=40)
    abstract: str | None = Field(default="", max_length=4000)
    context: str | None = Field(default="", max_length=2000)
    doi: str | None = Field(default=None, max_length=200)
    url: str | None = Field(default=None, max_length=1000)
    is_retracted: bool = False
    retraction_checked: bool | None = None


class EvidenceIn(BaseModel):
    source_id: Line | None = None
    source: SourceIn | None = None
    stance: Literal["supports", "refutes", "qualifies", "context"]
    evidence_type: Literal["replicated", "measurement", "analysis", "primary_text", "argument", "testimony"] | None = None
    tier: int | None = Field(default=None, ge=1, le=6)
    summary: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=800)]
    locator: str | None = Field(default=None, max_length=200)
    origin: Literal["manual", "openalex", "crossref", "openlibrary", "citation", "factcheck", "skill"] = "manual"

    @model_validator(mode="after")
    def _one_source(self):
        if not self.source_id and not self.source:
            raise ValueError("Give either source_id or a new source.")
        return self


class ModelChoice(BaseModel):
    provider: Line = ""
    model: Line = ""


class ModelsIn(BaseModel):
    preset: Line | None = None
    roles: dict[Literal[tuple(ROLES)], ModelChoice] | None = None  # type: ignore[valid-type]
    embed: ModelChoice | None = None
    jury: dict | None = None

    _jury = field_validator("jury")(classmethod(lambda cls, v: _check_json(v)))


class Gate:
    """Outermost layer. The app has no login, so it answers only to this computer's own names (and TD_ALLOWED_HOSTS),
    lets no other web page change anything, limits request size, and adds the browser's protective headers."""
    PAGES = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
             "font-src 'self' https://fonts.gstatic.com; img-src 'self' https: data: blob:; connect-src 'self'; "
             "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
    DOC_PAGES = ("/docs", "/docs/oauth2-redirect", "/redoc")
    API_DOCS = "object-src 'none'; base-uri 'none'; frame-ancestors 'none'"  # /docs and /redoc load scripts from a CDN

    def __init__(self, app, hosts: str = ""):
        self.app = app
        self.hosts = {"127.0.0.1", "localhost", "::1"}
        for entry in filter(None, (h.strip() for h in hosts.split(","))):
            name = self.allowed(entry)
            if name:
                self.hosts.add(name)
            else:
                log.warning("TD_ALLOWED_HOSTS: '%s' isn't a name or an address, so it is ignored. Write each one in full, "
                            "such as my-pc.example.net or 192.168.1.20.", entry)

    @staticmethod
    def name(host: str) -> str | None:
        """The name in a Host header, without its port; None when it isn't one."""
        m = re.fullmatch(r"(?:\[([0-9a-f:.]+)\]|([^\s:/@\[\]]+))(?::\d+)?", host.strip().lower())
        return (m.group(1) or m.group(2)) if m else None

    @classmethod
    def allowed(cls, entry: str) -> str | None:
        """The name in a TD_ALLOWED_HOSTS entry, which may be written as a web address or a bare IPv6 address."""
        text = re.sub(r"^[a-z]+://", "", entry.lower()).split("/")[0]
        name = cls.name(text) or text
        try:
            return ipaddress.ip_address(name).compressed
        except ValueError:
            return name if re.fullmatch(r"[a-z0-9._-]+", name) else None

    def refusal(self, scope, headers) -> tuple[int, str] | None:
        names = [k for k, _ in scope["headers"]]
        if names.count(b"host") > 1 or names.count(b"origin") > 1:  # no browser or tool sends two; which one counts is unclear
            return 400, "That request names its host or origin twice."
        host = headers.get("host", "")
        if self.name(host) not in self.hosts:
            return 400, ("This app only answers on 127.0.0.1 or localhost. "
                         "To use another name, add it to TD_ALLOWED_HOSTS in backend/.env and restart.")
        if scope["method"] not in ("GET", "HEAD", "OPTIONS"):
            origin = headers.get("origin")  # browsers send it; curl, skills and scripts don't
            if (origin and origin.partition("://")[2].lower() != host.lower()) or headers.get("sec-fetch-site") in ("cross-site", "same-site"):
                return 403, "Changes can only be made from the app itself, not from another page."
        size = headers.get("content-length", "")
        if size.isdecimal() and int(size) > MAX_BODY:
            return 413, "That request is too large."
        return None

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        docs = scope["path"] in self.DOC_PAGES
        extra = {"content-security-policy": self.API_DOCS if docs else self.PAGES, "x-content-type-options": "nosniff",
                 "x-frame-options": "DENY"}
        got = 0

        async def guarded_send(message):
            if message["type"] == "http.response.start":
                message["headers"] = [*message.get("headers", []), *((k.encode(), v.encode()) for k, v in extra.items())]
            await send(message)

        async def counted_receive():
            nonlocal got
            message = await receive()
            got += len(message.get("body", b""))
            if got > MAX_BODY:
                raise HTTPException(413, "That request is too large.")
            return message

        refused = self.refusal(scope, {k.decode("latin-1"): v.decode("latin-1") for k, v in scope["headers"]})
        if refused:
            return await JSONResponse({"detail": refused[1]}, refused[0])(scope, receive, guarded_send)
        await self.app(scope, counted_receive, guarded_send)


def _csv_cell(v):
    """Text a spreadsheet would run as a formula gets a leading apostrophe; numbers stay numbers."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        try:
            float(v)
        except ValueError:
            return "'" + v
    return v


class TextIn(BaseModel):
    text: str = Field(min_length=8, max_length=20000)
    originator: Line | None = None
    rerun: bool = False


def read_settings() -> Settings:
    """The settings, or one plain line naming the wrong one instead of a traceback."""
    try:
        return Settings.from_env()
    except ValueError as e:
        raise SystemExit(str(e)) from None


def config_path(settings) -> Path:
    return Path(settings.model_config_path) if settings.model_config_path else BACKEND_DIR / "model_config.json"


def build_llm(settings):
    if settings.llm_mode == "fake":
        return FakeLLM()
    return ModelRouter(settings, load_config(config_path(settings), settings))


def build_embedder(settings, llm=None):
    if settings.llm_mode == "fake":
        return HashEmbedder()
    return RoutedEmbedder(llm if isinstance(llm, ModelRouter) else build_llm(settings))


def in_background(fn, *args) -> asyncio.Future:
    """Run fn in a thread that never holds up closing the app, as asyncio.to_thread's threads do. An import cut off
    this way keeps what it had saved, and runs again when it is next due."""
    loop = asyncio.get_running_loop()
    done = loop.create_future()

    def settle(result, error):
        if not done.done():
            done.set_exception(error) if error else done.set_result(result)

    def work():
        result = error = None
        try:
            result = fn(*args)
        except Exception as e:
            error = e
        try:
            loop.call_soon_threadsafe(settle, result, error)
        except RuntimeError:  # the app has closed meanwhile
            pass
    threading.Thread(target=work, daemon=True).start()
    return done


def create_app(settings: Settings | None = None, llm=None, embedder=None, scholarly=None) -> FastAPI:
    settings = settings or read_settings()
    llm = llm or build_llm(settings)
    embedder = embedder or build_embedder(settings, llm)
    scholarly = scholarly or Scholarly(settings)
    engine = make_engine(settings.database_url)
    init_db(engine)
    SessionLocal = make_session_factory(engine)

    @asynccontextmanager
    async def lifespan(_app):
        if settings.autoseed:
            with SessionLocal() as s:
                seed(s, load_gold(GOLD_PATH))  # embeddings are computed lazily on first retrieval
            with SessionLocal() as s:  # the researched list straight away; the public databases in the background
                gazetteer.seed_sites(s, "curated" if settings.sites_seed != "none" else "none")
                s.query(SiteImport).filter_by(status="running").update({"status": "interrupted"})  # cut off when the app last closed
                s.commit()
        else:
            with SessionLocal() as s:
                gazetteer.rebuild_search_text(s)  # seeding does this otherwise
        tasks = []
        if settings.autoseed and settings.sites_seed == "full":
            refresh_state["seeding"] = True  # before the refresh loop looks
            tasks.append(in_background(seed_public))
        if settings.sites_refresh_days > 0:
            tasks.append(asyncio.create_task(refresh_loop()))
        if settings.subjects_check_days > 0:
            tasks.append(asyncio.create_task(subject_loop()))
        yield
        for t in tasks:
            t.cancel()

    leads_cache: dict = {}
    refresh_lock = threading.Lock()
    atlas_lock = threading.Lock()  # one writer at a time: identical additions would collide, and others be lost
    subject_lock = threading.Lock()  # the same subject saved twice at once is one subject
    refresh_state = {"running": None, "last_error": None, "seeding": False}

    def run_refresh(source, scope="megalithic", country_qid=None, bbox=None):
        if not refresh_lock.acquire(blocking=False):
            return None
        refresh_state["running"] = {"source": source, "scope": scope, "country_qid": country_qid, "bbox": bbox}
        try:
            run = gazetteer.refresh(SessionLocal, source, scope, country_qid, bbox, settings.contact_email)
            if (refresh_state["last_error"] or {}).get("source") == source:
                refresh_state["last_error"] = None
            return run
        except (site_sources.FetchError, gazetteer.SiteError) as e:
            refresh_state["last_error"] = {"source": source, "error": str(e)}
            return None
        except Exception:
            log.exception("Refreshing %s failed", source)
            refresh_state["last_error"] = {"source": source, "error": "Something unexpected went wrong. The app's log has the details."}
            return None
        finally:
            refresh_state["running"] = None
            refresh_lock.release()

    def seed_public():
        try:
            with SessionLocal() as s:
                gazetteer.seed_sites(s, "full")
        except Exception:
            log.exception("Loading the shipped atlas files failed")
        finally:
            refresh_state["seeding"] = False

    async def refresh_loop():
        """Keep the public databases fresh: check hourly, re-import a source when it is older than sites_refresh_days."""
        while True:
            while refresh_state.get("seeding"):
                await asyncio.sleep(5)
            for src in [x.strip() for x in settings.sites_sources.split(",") if x.strip()]:
                try:
                    with SessionLocal() as s:
                        due = gazetteer.due_for_refresh(s, src, settings.sites_refresh_days)
                    if due:
                        await in_background(run_refresh, src)
                except Exception:
                    log.exception("Checking whether %s needs a refresh failed", src)
            await asyncio.sleep(3600)

    outside_cache: dict = {}

    def outside(query: str, qid: str | None, fresh: bool = False) -> dict:
        """What outside sources hold on a subject; kept for six hours so moving between pages doesn't refetch."""
        import time as _t

        key = f"{gazetteer.fold(query)}|{qid or ''}"
        hit = outside_cache.get(key)
        if hit and not fresh and _t.time() - hit[0] < 6 * 3600:
            return hit[1]
        out = subject_sources.gather(query, qid=qid, email=settings.contact_email)
        if out.get("errors"):  # tried again next time; an earlier full answer stays
            return out
        outside_cache[key] = (_t.time(), out)
        if len(outside_cache) > 200:
            outside_cache.pop(next(iter(outside_cache)))
        return out

    def check_subject_now(subject_id: str, keep_unseen: bool = False):
        with SessionLocal() as s:
            sub = s.get(finder.Subject, subject_id)
            if sub is None:
                return None
            query, qid = sub.query, sub.qid
        data = outside(query, qid, fresh=True)
        with SessionLocal() as s:
            sub = s.get(finder.Subject, subject_id)
            return finder.check_subject(s, sub, data, keep_unseen=keep_unseen) if sub else None

    async def subject_loop():
        """Re-check watched subjects for new papers, books, deposits and atlas records; hourly look, per-subject interval."""
        while True:
            due = []
            try:
                with SessionLocal() as s:
                    due = [x.subject_id for x in finder.due_subjects(s, settings.subjects_check_days)]
            except Exception:
                log.exception("Looking up the watched subjects failed")
            for sid in due:
                try:
                    await in_background(check_subject_now, sid, True)
                except subject_sources.FetchError:
                    pass
                except Exception:  # one subject's trouble must not end the checks; it stays due and is tried again
                    log.exception("Checking the subject %s failed", sid)
                await asyncio.sleep(5)
            await asyncio.sleep(3600)

    app = FastAPI(title="Truth-Decoder", lifespan=lifespan)
    origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    if origins:
        from fastapi.middleware.cors import CORSMiddleware

        # Read-only: other local apps may fetch data, but can't change the archive.
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET"], allow_headers=[])
    app.add_middleware(Gate, hosts=settings.allowed_hosts)

    def db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    @app.exception_handler(RequestValidationError)
    async def _invalid(_req: Request, exc: RequestValidationError):
        """What was wrong and where, without repeating what was sent."""
        detail = [{k: e[k] for k in ("type", "loc", "msg")} for e in exc.errors()]
        return Response(json.dumps({"detail": detail}, default=str), 422, media_type="application/json")

    @app.exception_handler(ScholarlyError)
    async def _scholarly(_req: Request, exc: ScholarlyError):
        return JSONResponse(status_code=502, content={"detail": str(exc)})

    @app.exception_handler(sky.SkyError)
    async def _sky(_req: Request, exc: sky.SkyError):
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(erosion.ErosionError)
    async def _erosion(_req: Request, exc: erosion.ErosionError):
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(skillbook.SkillError)
    async def _skill(_req: Request, exc: skillbook.SkillError):
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(ledger.AnomalyError)
    async def _anomaly(_req: Request, exc: ledger.AnomalyError):
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(LLMResponseError)
    async def _bad_model(_req: Request, exc: LLMResponseError):
        return JSONResponse(status_code=502, content={"detail": str(exc)})

    @app.exception_handler(LLMUnavailable)
    async def _unavailable(_req: Request, exc: LLMUnavailable):
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    def latest(s, claim_id):
        v = s.query(Verdict).filter_by(claim_id=claim_id).order_by(Verdict.version.desc()).first()
        return verdict_to_dict(v) if v else None

    def last_graded(s, claim_id):
        """The verdict that counts: the latest one, unless its answer was rejected or found no evidence."""
        v = latest_graded(s, claim_id)
        return verdict_to_dict(v) if v else None

    def get_claim(s, claim_id) -> Claim:
        claim = s.get(Claim, claim_id)
        if claim is None:
            raise HTTPException(404, f"No claim with id {claim_id}.")
        return claim

    def claim_summary(c: Claim, v: dict | None) -> dict:
        return {"claim_id": c.claim_id, "text": c.text, "claim_type": c.claim_type, "originator": c.originator,
                "cluster": c.cluster, "created_by": c.created_by, "stance": c.stance, "topic": c.topic,
                "latest": {k: v[k] for k in ("grade", "confidence", "status", "needs_review", "version", "judged_by")} if v else None}

    @app.get("/api/health")
    def health(s=Depends(db)):
        return {"status": "ok", "mode": settings.llm_mode, "embedder": embedder.name,
                "models": {r: llm.name_for(r) for r in ("extract", "advocate", "critic", "judge")},
                "claims": s.query(Claim).count(), "jury": len(llm.jurors()) if hasattr(llm, "jurors") else 0}

    @app.get("/api/claims")
    def list_claims(s=Depends(db)):
        claims = s.query(Claim).order_by(Claim.cluster, Claim.claim_id).all()
        verdicts = latest_verdicts(s)
        return [claim_summary(c, verdict_to_dict(verdicts[c.claim_id]) if c.claim_id in verdicts else None)
                | {"last_graded": standing(s, c.claim_id, verdicts.get(c.claim_id))} for c in claims]

    @app.get("/api/claims/{claim_id}")
    def claim_detail(claim_id: str, s=Depends(db)):
        c = get_claim(s, claim_id)
        evidence = []
        for ev, src in (s.query(EvidenceItem, Source).join(Source, EvidenceItem.source_id == Source.source_id)
                        .filter(EvidenceItem.claim_id == claim_id).order_by(EvidenceItem.tier)):
            evidence.append({"evidence_id": ev.evidence_id, "stance": ev.stance, "tier": ev.tier, "evidence_type": ev.evidence_type, "summary": ev.summary,
                             "locator": ev.locator, "checks": ev.checks or {}, "source_id": src.source_id,
                             "source_title": src.title, "authors": src.authors, "year": src.year, "doi": src.doi,
                             "url": src.url, "layer": src.layer, "kind": src.kind,
                             "needs_verification": src.needs_verification})
        history = s.query(Verdict).filter_by(claim_id=claim_id).order_by(Verdict.version).all()
        gold = next((verdict_to_dict(v) for v in history if v.judged_by.startswith("gold")), None)
        deps = []
        for e in s.query(Edge).filter_by(src=claim_id, rel="DEPENDS_ON"):
            other = s.get(Claim, e.dst)
            lv = last_graded(s, e.dst)  # the one that caps this claim
            deps.append({"claim_id": e.dst, "text": other.text if other else e.dst, "grade": lv["grade"] if lv else None, "note": e.note})
        dependents = [{"claim_id": e.src, "text": (s.get(Claim, e.src).text if s.get(Claim, e.src) else e.src)}
                      for e in s.query(Edge).filter_by(dst=claim_id, rel="DEPENDS_ON")]
        notes = [{"rel": e.rel, "target": e.dst, "note": e.note} for e in s.query(Edge).filter_by(src=claim_id, rel="DISAMBIGUATE_FROM")]
        latest_v = history[-1] if history else None
        own_ids = {e["evidence_id"] for e in evidence}
        cited = set(latest_v.cited_evidence or []) if latest_v else set()
        if latest_v:
            for group in (latest_v.rationale or [], latest_v.advocate or [], latest_v.critic or []):
                cited |= {str(c) for item in group for c in item.get("cites", [])}
        related = []
        for cid in sorted(cited - own_ids):
            ch = s.get(Chunk, cid) if cid.startswith("CH-") else None
            ev = s.get(EvidenceItem, ch.evidence_id if ch and ch.evidence_id else cid)
            src = s.get(Source, ch.source_id if ch else ev.source_id) if (ch or ev) else None
            if src is None:
                continue
            related.append({"evidence_id": cid, "summary": ev.summary if ev else ch.text,
                            "tier": ev.tier if ev else None,
                            "stance": (latest_v.stances or {}).get(cid, ev.stance if ev and not ch else "unassessed"),
                            "origin_claim_id": ev.claim_id if ev else None, "source_title": src.title,
                            "authors": src.authors, "year": src.year, "url": src.url, "doi": src.doi,
                            "needs_verification": src.needs_verification})
        return {"claim": claim_summary(c, None) | {"origin_ref": c.origin_ref}, "evidence": evidence,
                "latest": verdict_to_dict(history[-1]) if history else None, "last_graded": last_graded(s, claim_id), "gold": gold,
                "history": [{"version": v.version, "grade": shown_grade(v)[0], "confidence": shown_grade(v)[1], "status": v.status,
                             "judged_by": v.judged_by, "judged_at": v.judged_at.isoformat() if v.judged_at else None} for v in history],
                "related": related, "rivals": rivals(s, claim_id), "dependencies": deps, "dependents": dependents, "provenance": trace_claim(s, claim_id).primary_sources,
                "disambiguation": notes, "analyses": skillbook.list_analyses(s, claim_id=claim_id),
                "anomalies": [{k: a[k] for k in ("anomaly_id", "title", "status")} for a in ledger.list_anomalies(s) if claim_id in a["claim_ids"]]}

    @app.get("/api/claims/{claim_id}/brief.json")
    def claim_brief(claim_id: str, s=Depends(db)):
        d = claim_detail(claim_id, s)
        return skillbook.brief(s, d, d["anomalies"])

    @app.post("/api/claims/{claim_id}/evidence")
    def post_evidence(claim_id: str, body: EvidenceIn, s=Depends(db)):
        payload = body.model_dump()
        try:
            return add_evidence(s, claim_id, payload, origin=body.origin)
        except KeyError as exc:
            raise HTTPException(404, str(exc).strip("'\""))
        except EvidenceError as exc:
            raise HTTPException(422, str(exc))

    @app.post("/api/claims/{claim_id}/scout")
    def scout_claim(claim_id: str, s=Depends(db)):
        get_claim(s, claim_id)
        return scout(s, claim_id, llm, scholarly)

    @app.post("/api/claims/{claim_id}/assess")
    def assess_candidate(claim_id: str, candidate: CandidateIn, s=Depends(db)):
        get_claim(s, claim_id)
        return assess(s, claim_id, candidate.model_dump(), llm)

    @app.post("/api/claims/{claim_id}/factchecks")
    def factchecks(claim_id: str, s=Depends(db)):
        c = get_claim(s, claim_id)
        return {"candidates": mark_on_file(s, claim_id, scholarly.factchecks(c.text))}

    @app.get("/api/sources/{source_id}/citing")
    def citing(source_id: str, claim_id: str | None = None, s=Depends(db)):
        src = s.get(Source, source_id)
        if src is None:
            raise HTTPException(404, f"No source with id {source_id}.")
        if not src.doi:
            raise HTTPException(422, "This source has no DOI, so its citations can't be looked up. Add a DOI first.")
        cands = scholarly.citing_contexts(src.doi)
        return {"source_id": source_id, "candidates": mark_on_file(s, claim_id, cands) if claim_id else cands}

    @app.post("/api/sources/verify")
    def verify(only_flagged: bool = False, s=Depends(db)):
        return verify_sources(s, scholarly, only_flagged=only_flagged)

    @app.get("/api/claims/{claim_id}/dossier.md")
    def dossier(claim_id: str, s=Depends(db)):
        get_claim(s, claim_id)
        return Response(claim_dossier(s, claim_id), media_type="text/markdown; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{claim_id}.md"'})

    @app.get("/api/export/dossiers.md")
    def all_dossiers(s=Depends(db)):
        return Response(archive_dossier(s), media_type="text/markdown; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="truth-decoder-archive.md"'})

    @app.post("/api/extract")
    def extract(body: TextIn, s=Depends(db)):
        return {"claims": extract_claims(s, body.text, llm, embedder, settings, body.originator)}

    @app.post("/api/trace/{claim_id}")
    def trace(claim_id: str, s=Depends(db)):
        get_claim(s, claim_id)
        return trace_claim(s, claim_id).to_dict()

    @app.post("/api/retrieve/{claim_id}")
    def retrieve_evidence(claim_id: str, s=Depends(db)):
        c = get_claim(s, claim_id)
        return {"items": retrieve(s, c, embedder, settings.k_per_layer, settings.retrieval_min_score)}

    @app.post("/api/adjudicate/{claim_id}")
    def adjudicate_claim(claim_id: str, s=Depends(db)):
        get_claim(s, claim_id)
        return adjudicate(s, claim_id, llm, embedder, settings)

    @app.post("/api/decode")
    def decode(body: TextIn, s=Depends(db)):
        out = []
        for item in extract_claims(s, body.text, llm, embedder, settings, body.originator):
            existing = latest(s, item["claim_id"])
            reuse = existing and existing["grade"] and not body.rerun
            try:
                out.append(item | {"verdict": existing if reuse else adjudicate(s, item["claim_id"], llm, embedder, settings)})
            except (LLMUnavailable, LLMResponseError) as exc:  # keep the claims already judged
                s.rollback()
                out.append(item | {"verdict": existing, "error": str(exc)})
        return {"claims": out}

    def models_state():
        try:
            load_env(again=True)  # pick up keys added since startup
        except ValueError as e:
            log.warning("%s", e)
        presets = {k: {"label": v["label"], "description": v["description"], "roles": {r: list(pm) for r, pm in v["roles"].items()},
                       "providers": sorted({p for p, _ in v["roles"].values()} | ({v["embed"][0]} if v["embed"] else set()))}
                   for k, v in PRESETS.items()}
        providers = {k: {"label": v["label"], "key_env": v["key_env"], "embeds": v["embeds"]} for k, v in PROVIDERS.items()}
        if not isinstance(llm, ModelRouter):
            return {"editable": False, "mode": settings.llm_mode, "roles": {r: {"provider": "offline", "model": llm.name_for(r)}
                    for r in ("extract", "advocate", "critic", "judge")}, "embed": {"provider": "offline", "model": embedder.name},
                    "providers": providers, "keys": key_status(), "presets": presets, "warnings": []}
        cfg = llm.config
        return {"editable": True, "mode": settings.llm_mode, "roles": cfg["roles"], "embed": cfg["embed"], "jury": cfg.get("jury"),
                "providers": providers, "keys": key_status(), "presets": presets, "warnings": warnings(cfg)}

    @app.get("/api/models")
    def get_models():
        return models_state()

    @app.put("/api/models")
    def put_models(body: ModelsIn):
        if not isinstance(llm, ModelRouter):
            raise HTTPException(409, "Offline test mode is on (TD_LLM_MODE=fake). Set TD_LLM_MODE=live in backend/.env and restart to use real models.")
        if body.preset:
            if body.preset not in PRESETS:
                raise HTTPException(422, f"Unknown line-up '{body.preset}'.")
            cfg = apply_preset(llm.config, body.preset)
        else:
            cfg = merge_config(llm.config, body.model_dump(exclude_none=True))
        errors = validate_config(cfg)
        if errors:
            raise HTTPException(422, "; ".join(errors))
        llm.config = cfg
        save_config(config_path(settings), cfg)
        return models_state()

    @app.get("/api/dashboard")
    def dashboard(s=Depends(db)):
        rows, verdicts = [], latest_verdicts(s)
        for c in s.query(Claim).order_by(Claim.cluster, Claim.claim_id):
            v = verdict_to_dict(verdicts[c.claim_id]) if c.claim_id in verdicts else {}
            rows.append({"claim_id": c.claim_id, "text": c.text, "cluster": c.cluster, "claim_type": c.claim_type, "stance": c.stance, "topic": c.topic,
                         "created_by": c.created_by, "grade": v.get("grade"), "confidence": v.get("confidence"),
                         "needs_review": bool(v.get("needs_review")), "status": v.get("status"),
                         "last_graded": v if v.get("grade") else last_graded(s, c.claim_id)})
        ids = {r["claim_id"] for r in rows}
        grade_counts: dict = {}
        for r in rows:
            grade_counts[r["grade"] or "ungraded"] = grade_counts.get(r["grade"] or "ungraded", 0) + 1
        tiers: dict = {}
        for (tier,) in s.query(EvidenceItem.tier):
            tiers[str(tier)] = tiers.get(str(tier), 0) + 1
        layers: dict = {}
        for (layer,) in s.query(Source.layer):
            layers[layer] = layers.get(layer, 0) + 1
        edges = [{"src": e.src, "dst": e.dst} for e in s.query(Edge).filter_by(rel="DEPENDS_ON") if e.src in ids and e.dst in ids]
        allx = ledger.list_anomalies(s)
        favour = ["ANOM-GOBEKLI-AGE", "ANOM-MONTE-VERDE", "ANOM-SPHINX-WEATHERING", "ANOM-PYRAMID-SHAFTS"]
        allx.sort(key=lambda a: favour.index(a["anomaly_id"]) if a["anomaly_id"] in favour else 99)
        picks = [a for a in allx if a["status"] == "overturned_consensus"][:2] + [a for a in allx if a["status"] in ("open", "disputed_observation")][:2]
        return {"claims": rows, "head_to_head": head_to_head(s, verdicts), "anomalies": ledger.summary(s),
                "anomaly_highlights": [{k: a[k] for k in ("anomaly_id", "title", "status", "observation")} for a in picks],
                "grade_counts": grade_counts, "edges": edges, "tiers": tiers, "layers": layers,
                "totals": {"claims": len(rows), "sources": s.query(Source).count(), "evidence": s.query(EvidenceItem).count(),
                           "unverified": s.query(Source).filter(Source.needs_verification.is_(True)).count(),
                           "retracted": s.query(Source).filter(Source.is_retracted.is_(True)).count(),
                           "needs_review": sum(r["needs_review"] for r in rows), "lexicon": s.query(LexiconEntry).count()},
                "models": {r: llm.name_for(r) for r in ("extract", "advocate", "critic", "judge")},
                "jury": llm.jurors() if hasattr(llm, "jurors") else []}

    @app.get("/api/lexicon")
    def lexicon(s=Depends(db)):
        return [{"esoteric": x.esoteric, "modern": x.modern, "is_real_science": x.is_real_science, "fit": x.fit,
                 "edge_type": x.edge_type, "overstatement_risk": x.overstatement_risk, "note": x.note}
                for x in s.query(LexiconEntry).order_by(LexiconEntry.id)]

    @app.get("/api/graph/{claim_id}")
    def graph(claim_id: str, depth: int = 2, s=Depends(db)):
        get_claim(s, claim_id)
        nodes, edges, frontier = {claim_id}, [], {claim_id}
        for _ in range(max(1, min(depth, 4))):
            nxt = set()
            for e in s.query(Edge).filter((Edge.src.in_(frontier)) | (Edge.dst.in_(frontier))):
                edges.append({"src": e.src, "dst": e.dst, "rel": e.rel})
                nxt |= {e.src, e.dst} - nodes
            nodes |= nxt
            frontier = nxt
        unique = {(e["src"], e["dst"], e["rel"]): e for e in edges}
        return {"nodes": sorted(nodes), "edges": list(unique.values())}

    # ---------------- anomaly ledger
    @app.get("/api/anomalies")
    def list_anomalies(status: str | None = None, s=Depends(db)):
        return {"anomalies": ledger.list_anomalies(s, status), "summary": ledger.summary(s), "statuses": ledger.STATUSES}

    @app.get("/api/anomalies/{anomaly_id}")
    def get_anomaly(anomaly_id: str, s=Depends(db)):
        a = s.get(ledger.Anomaly, anomaly_id)
        if a is None:
            raise HTTPException(404, f"No anomaly with id {anomaly_id}.")
        d = ledger.to_dict(s, a)
        d["computed"] = ledger.run_checks(d)
        return d

    @app.post("/api/anomalies", status_code=201)
    def create_anomaly(body: AnomalyIn, s=Depends(db)):
        return ledger.create(s, body.model_dump())

    @app.patch("/api/anomalies/{anomaly_id}")
    def patch_anomaly(anomaly_id: str, body: AnomalyPatch, s=Depends(db)):
        changes = body.model_dump(exclude_none=True)
        note = changes.pop("note", None)
        try:
            return ledger.update(s, anomaly_id, changes, note)
        except KeyError:
            raise HTTPException(404, f"No anomaly with id {anomaly_id}.") from None

    # ---------------- skills
    @app.get("/api/skills")
    def skills_info(s=Depends(db)):
        counts = {k: s.query(skillbook.Analysis).filter_by(skill=k).count() for k in skillbook.SKILLS}
        return {"skills": {k: {**v, "analyses": counts[k]} for k, v in skillbook.SKILLS.items()},
                "recent": skillbook.list_analyses(s, limit=12)}

    @app.post("/api/analyses", status_code=201)
    def post_analysis(body: AnalysisIn, s=Depends(db)):
        return skillbook.file_analysis(s, body.skill, claim_id=body.claim_id, anomaly_id=body.anomaly_id, site_id=body.site_id,
                                       title=body.title, text=body.text, payload=body.payload, produced_by=body.produced_by)

    @app.get("/api/analyses")
    def get_analyses(claim_id: str | None = None, anomaly_id: str | None = None, skill: str | None = None, site_id: str | None = None,
                     limit: int = 50, s=Depends(db)):
        return skillbook.list_analyses(s, claim_id, anomaly_id, skill, limit, site_id=site_id)

    @app.get("/api/analyses/{analysis_id}")
    def get_analysis(analysis_id: Annotated[int, PathParam(le=MAX_ROW)], s=Depends(db)):
        a = s.get(skillbook.Analysis, analysis_id)
        if a is None:
            raise HTTPException(404, f"No analysis {analysis_id}.")
        return skillbook.to_dict(a)

    @app.delete("/api/analyses/{analysis_id}")
    def delete_analysis(analysis_id: Annotated[int, PathParam(le=MAX_ROW)], s=Depends(db)):
        a = s.get(skillbook.Analysis, analysis_id)
        if a is None:
            raise HTTPException(404, f"No analysis {analysis_id}.")
        s.delete(a)
        s.commit()
        return {"deleted": analysis_id}

    @app.get("/api/graph.json")
    def archive_graph(sources: bool = False, s=Depends(db)):
        return skillbook.graph_json(s, include_sources=sources)

    # ---------------- site gazetteer
    def site_filters(q=None, kind=None, country=None, status=None, curated=None, megalithic=None, oriented=None, new_days=None,
                     date_from=None, date_to=None, category=None):
        from datetime import datetime, timedelta, timezone

        if kind and kind not in gazetteer.KINDS:
            raise HTTPException(422, f"Unknown kind {kind}.")
        if status and status not in gazetteer.STATUSES:
            raise HTTPException(422, f"Unknown status {status}.")
        if category and category not in gazetteer.CATEGORIES:
            raise HTTPException(422, "Category is site or object.")
        new_since = datetime.now(timezone.utc) - timedelta(days=new_days) if new_days else None
        return {"q": (q or "")[:200] or None, "kind": kind, "country": country, "status": status, "curated": curated,
                "megalithic": megalithic, "oriented": oriented, "new_since": new_since, "date_from": date_from, "date_to": date_to,
                "category": category}

    def get_site(s, site_id) -> "gazetteer.Site":
        site = s.get(gazetteer.Site, site_id)
        if site is None:
            raise HTTPException(404, f"No site with id {site_id}.")
        return site

    @app.exception_handler(gazetteer.SiteError)
    async def _site_err(_req: Request, exc: gazetteer.SiteError):
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(site_sources.FetchError)
    async def _fetch_err(_req: Request, exc: site_sources.FetchError):
        return JSONResponse(status_code=502, content={"detail": str(exc)})

    # ---------------------------------------------------------------- search and subjects
    @app.exception_handler(finder.SearchError)
    async def _search_err(_req: Request, exc: finder.SearchError):
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.get("/api/search")
    def search_everything(q: str = Query(min_length=1, max_length=200), per_group: int = Query(default=8, ge=1, le=50),
                          groups: str | None = None, s=Depends(db)):
        want = [g for g in (groups or "").split(",") if g in finder.GROUPS] or None
        return finder.search_all(s, q, per_group=per_group, groups=want)

    Asked = Annotated[str | None, Query(max_length=200)]
    Offset = Annotated[int, Query(ge=0, le=100_000)]

    @app.get("/api/library")
    def library_works(q: Asked = None, person: Asked = None, side: Literal[library.SIDES] | None = None, claim: Asked = None, kind: Literal[library.KINDS] | None = None,
                      status: Literal[library.STATUSES] | None = None, basis: Literal[library.BASES] | None = None,
                      limit: int = Query(default=30, ge=1, le=200), offset: Offset = 0):
        return library.works(q, person, side, claim, kind, status, basis, limit, offset)

    @app.get("/api/library/people")
    def library_people(q: Asked = None, limit: int = Query(default=50, ge=1, le=500), offset: Offset = 0):
        return library.people(q, limit, offset)

    @app.get("/api/library/people/{person_id}")
    def library_person(person_id: str):
        found = library.person(person_id)
        if found is None:
            raise HTTPException(404, "Nobody in the library has that address.")
        return found

    @app.get("/api/library/claims")
    def library_claims(q: Asked = None, person: Asked = None, app_claim: Asked = None, limit: int = Query(default=30, ge=1, le=200), offset: Offset = 0):
        return library.claims(q, person, app_claim, limit, offset)

    @app.get("/api/materials")
    def list_materials(q: str = Query("", max_length=200), limit: int = Query(200, ge=1, le=500), offset: int = Query(0, ge=0)):
        """Stones, metals and other materials with their density and strength; those used at the most sites first."""
        r = materials.listing(q, limit, offset)
        for x in r["items"]:
            x["wear"] = erosion.wear(x["id"])
        return r

    @app.get("/api/materials/{material_id}")
    def read_material(material_id: str):
        m = materials.one(material_id)
        if m is None:
            raise HTTPException(404, "This material isn't on file. See /api/materials for the ones that are.")
        return {**m, "wear": erosion.wear(material_id)}

    @app.get("/api/measurements")
    def list_measurements():
        """Places with sound, stone, wear or precision results, those with a map first."""
        return measurements.listing()

    @app.get("/api/measurements/{place_id}")
    def read_measurements(place_id: str, s=Depends(db)):
        """One place, part by part: every result with its method and source, what differs and why it might, and what nobody has tested."""
        p = measurements.one(place_id)
        if p is None:
            raise HTTPException(404, "No measurements are on file under that name. See /api/measurements for the places that have some.")
        return {**p, "site": gazetteer.find_site(s, None, p["qid"]) if p.get("qid") else None}

    @app.get("/api/erosion")
    def erosion_info():
        """Rain histories, field records, examples and the test record for the wear sums."""
        return erosion.info()

    @app.post("/api/erosion")
    def erosion_run(body: ErosionIn):
        """The loss to expect for each starting date and, for a measured loss, the range of dates that suits it. Changes nothing."""
        return erosion.run(body.model_dump(by_alias=True))

    @app.get("/api/subject/outside")
    async def subject_outside(q: str = Query(min_length=2, max_length=200, pattern=r"\S"), qid: str | None = Query(default=None, pattern=r"^Q\d+$"),
                              fresh: bool = False):
        data = await asyncio.to_thread(outside, q, qid, fresh)
        return {**data, "sources": subject_sources.SOURCES}

    @app.get("/api/subjects")
    def list_subjects(s=Depends(db)):
        rows = s.query(finder.Subject).order_by(finder.Subject.created_at.desc()).all()
        return {"subjects": [finder.subject_dict(x, full=False) for x in rows], "check_every_days": settings.subjects_check_days}

    def get_subject(s, subject_id):
        sub = s.get(finder.Subject, subject_id)
        if sub is None:
            raise HTTPException(404, f"No saved subject {subject_id}.")
        return sub

    @app.get("/api/subjects/find")
    def find_subject(q: str = Query(min_length=1, max_length=200), qid: str | None = Query(default=None, pattern=r"^Q\d+$"), s=Depends(db)):
        sub = finder.find_subject(s, q, qid)
        return {"subject": finder.subject_dict(sub) if sub else None}

    @app.get("/api/subjects/{subject_id}")
    def read_subject(subject_id: str, s=Depends(db)):
        return finder.subject_dict(get_subject(s, subject_id))

    @app.post("/api/subjects", status_code=201)
    def save_subject(body: SubjectIn):
        data = outside(body.query, body.qid)
        with subject_lock, SessionLocal() as s:
            return finder.save_subject(s, body.query, body.qid, data, body.title, body.notes, body.watch)

    @app.patch("/api/subjects/{subject_id}")
    def update_subject(subject_id: str, body: SubjectPatch, s=Depends(db)):
        sub = get_subject(s, subject_id)
        if body.title is not None:
            sub.title = body.title.strip()[:200] or sub.query
        if body.notes is not None:
            sub.notes = body.notes
        if body.watch is not None:
            sub.watch = body.watch
        s.commit()
        return finder.subject_dict(sub)

    @app.post("/api/subjects/{subject_id}/check")
    async def check_subject(subject_id: str, s=Depends(db)):
        get_subject(s, subject_id)
        return await asyncio.to_thread(check_subject_now, subject_id)

    @app.delete("/api/subjects/{subject_id}", status_code=204)
    def delete_subject(subject_id: str, s=Depends(db)):
        s.delete(get_subject(s, subject_id))
        s.commit()
        return Response(status_code=204)

    @app.get("/api/sites")
    def list_sites(q: str | None = None, kind: str | None = None, country: str | None = None, status: str | None = None,
                   curated: bool | None = None, megalithic: bool | None = None, oriented: bool | None = None,
                   new_days: int | None = Query(default=None, ge=1, le=3650), date_from: YearFilter = None, date_to: YearFilter = None,
                   category: str | None = None, limit: int = 50,
                   offset: int = Query(default=0, le=MAX_ROW), s=Depends(db)):
        f = site_filters(q, kind, country, status, curated, megalithic, oriented, new_days, date_from, date_to, category)
        return gazetteer.search(s, limit=max(1, min(limit, 500)), offset=max(0, offset), **f)

    @app.get("/api/sites/points")
    def site_points(q: str | None = None, kind: str | None = None, country: str | None = None, status: str | None = None,
                    curated: bool | None = None, megalithic: bool | None = None, oriented: bool | None = None,
                    new_days: int | None = Query(default=None, ge=0, le=100_000), date_from: YearFilter = None, date_to: YearFilter = None, category: str | None = None,
                    s=Depends(db)):
        # Already plain JSON: returning it as a response skips FastAPI's walk over 125,000 values.
        return JSONResponse(gazetteer.points(s, **site_filters(q, kind, country, status, curated, megalithic, oriented, new_days, date_from,
                                                               date_to, category)))

    @app.get("/api/sites/facets")
    def site_facets(s=Depends(db)):
        out = gazetteer.facets(s)
        out["imports"] = gazetteer.imports(s, 12)
        out["refresh"] = {"every_days": settings.sites_refresh_days, "sources": settings.sites_sources,
                          "running": refresh_state["running"], "last_error": refresh_state["last_error"],
                          "seeding": refresh_state["seeding"]}
        return out

    @app.get("/api/sites/imports")
    def site_imports(s=Depends(db)):
        return {"imports": gazetteer.imports(s, 50), "running": refresh_state["running"], "last_error": refresh_state["last_error"]}

    @app.post("/api/sites/import", status_code=202)
    async def site_import(body: SiteImportIn):
        if refresh_state["seeding"]:
            raise HTTPException(409, "The atlas is still loading the records it ships with; try again in a minute.")
        if refresh_state["running"]:
            raise HTTPException(409, "An import is already running; try again when it finishes.")
        if body.source == "osm" and body.scope == "archaeological" and not body.bbox:
            raise HTTPException(422, "Every archaeological site in OpenStreetMap is too many for one import; give a bbox.")
        in_background(run_refresh, body.source, body.scope, body.country_qid, body.bbox)
        return {"started": body.model_dump(), "check": "/api/sites/imports"}

    @app.post("/api/sites/import/file")
    def site_import_file(body: SiteFileIn, s=Depends(db)):
        try:
            records = site_sources.parse_file(body.filename, body.content)
        except (ValueError, ET_ParseError, site_sources.FetchError) as e:
            raise HTTPException(422, f"Couldn't read {body.filename}: {e}") from None
        except (AttributeError, TypeError, LookupError, RecursionError, csv.Error):
            raise HTTPException(422, f"Couldn't read {body.filename}: it isn't laid out the way this kind of file should be.") from None
        if not records:
            raise HTTPException(422, "No sites found in the file.")
        if len(records) > 200_000:
            raise HTTPException(422, "That's more than 200,000 rows; split the file.")
        with atlas_lock:
            return gazetteer.merge(s, records, source=f"file:{body.filename}", scope="file", params={"filename": body.filename}, origin="file")

    @app.get("/api/sites/leads")
    def site_leads(days: int = 365):
        key = f"leads:{days}"
        hit = leads_cache.get(key)
        import time as _t

        if hit and _t.time() - hit[0] < 6 * 3600:
            return hit[1]
        out = {"leads": site_sources.leads(settings.contact_email, max(30, min(days, 1825))),
               "note": "Recent papers on megalithic sites and new discoveries, from OpenAlex. Add a site when a paper gives its location."}
        leads_cache[key] = (_t.time(), out)
        return out

    @app.get("/api/sites/export.csv")
    def site_export_csv(q: str | None = None, kind: str | None = None, country: str | None = None, status: str | None = None,
                        curated: bool | None = None, megalithic: bool | None = None, oriented: bool | None = None,
                        category: str | None = None, s=Depends(db)):
        buf = io.StringIO()
        rows = gazetteer.export_rows(s, **site_filters(q, kind, country, status, curated, megalithic, oriented, category=category))
        first = next(rows, None)
        if first:
            w = csv.DictWriter(buf, fieldnames=list(first))
            w.writeheader()
            w.writerows({k: _csv_cell(v) for k, v in row.items()} for row in itertools.chain([first], rows))
        return Response(buf.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="truth-decoder-sites.csv"'})

    @app.get("/api/sites/export.geojson")
    def site_export_geojson(q: str | None = None, kind: str | None = None, country: str | None = None, status: str | None = None,
                            curated: bool | None = None, megalithic: bool | None = None, oriented: bool | None = None,
                            category: str | None = None, s=Depends(db)):
        feats = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [r.pop("lon"), r.pop("lat")]}, "properties": r}
                 for r in gazetteer.export_rows(s, **site_filters(q, kind, country, status, curated, megalithic, oriented, category=category))
                 if r["lat"] is not None]
        return JSONResponse({"type": "FeatureCollection", "attribution": gazetteer.EXPORT_ATTRIBUTION, "features": feats},
                            headers={"Content-Disposition": 'attachment; filename="truth-decoder-sites.geojson"'})

    @app.post("/api/sites", status_code=201)
    def create_site(body: SiteIn, s=Depends(db)):
        with atlas_lock:
            site, matched = gazetteer.add_site(s, body.record(), body.origin)
        return {**site, "matched_existing": matched}

    def base_of(request: Request) -> str:
        return str(request.base_url).rstrip("/")

    @app.get("/api/sites/{site_id}")
    def read_site(site_id: str, request: Request, s=Depends(db)):
        site = get_site(s, site_id)
        return {**gazetteer.detail(site), "analyses": skillbook.list_analyses(s, site_id=site_id, limit=50),
                "pipeline": skillbook.pipeline(s, site, base_of(request))}

    @app.get("/api/sites/{site_id}/physical")
    def site_physical(site_id: str, s=Depends(db)):
        """What a site or object is made of, each stone with the source that names it, and how fast weather wears a site's stone."""
        site = get_site(s, site_id)
        out = materials.for_site((site.external_ids or {}).get("wikidata"), site.name)
        near = erosion.region_near(site.lat, site.lon) if site.category != "object" else None
        starts = erosion.dates_of(gazetteer.detail(site))
        for x in out["stones"]:
            x["wear"] = None if site.category == "object" else erosion.wear(x["id"], near and near["id"], starts)
        kinds = [x["wear"]["kind"] for x in out["stones"] if (x.get("wear") or {}).get("kind")]
        qid = (site.external_ids or {}).get("wikidata")
        record = materials.record_of(qid, site.name)
        return {**out, **measurements.for_site(qid, record["name"] if record else site.name), "rain_history": near and {"id": near["id"], "name": near["name"]}, "test_record": erosion.record(*kinds) if kinds else None}

    @app.get("/api/sites/{site_id}/brief.json")
    def site_brief(site_id: str, request: Request, s=Depends(db)):
        """Everything a research skill needs on one site or object, and how to file back."""
        from app.rivals import claim_card

        site = get_site(s, site_id)
        detail = gazetteer.detail(site)
        found = finder.search_all(s, site.name or site_id, per_group=6, groups=["claims", "anomalies", "sources", "evidence", "analyses"]) \
            if site.name and len(gazetteer.fold(site.name)) >= 3 else {"groups": []}
        related = {"claims": [c for c in (claim_card(s, cid) for cid in site.claim_ids or []) if c],
                   "anomalies": [{"anomaly_id": a.anomaly_id, "title": a.title, "status": a.status, "observation": a.observation}
                                 for a in (s.get(ledger.Anomaly, aid) for aid in site.anomaly_ids or []) if a],
                   "search_hits": {g["type"]: [{"id": i["id"], "title": i["title"]} for i in g["items"]] for g in found["groups"]}}
        return skillbook.site_brief(s, site, detail, related, base_of(request))

    @app.post("/api/sites/{site_id}/additions")
    def site_additions(site_id: str, body: SiteAdditionsIn, s=Depends(db)):
        payload = {"status": body.status, "mainstream_date": body.mainstream_date.plain() if body.mainstream_date else None,
                   "alternative_dates": [d.plain() for d in body.alternative_dates],
                   "orientations": [o.model_dump() for o in body.orientations], "notes": body.notes, "added_by": body.added_by,
                   "source": body.source.model_dump() if body.source else None,
                   "mainstream_reading": body.mainstream_reading.plain() if body.mainstream_reading else None,
                   "alternative_readings": [r.plain() for r in body.alternative_readings],
                   "found_at": body.found_at.plain() if body.found_at else None, "material": body.material, "held_at": body.held_at}
        with atlas_lock:  # read inside the lock too, or the later of two additions would undo the earlier
            return gazetteer.add_to_site(s, get_site(s, site_id), payload, body.origin)

    @app.get("/api/sites/{site_id}/orientation")
    def site_orientation(site_id: str, tolerance: float = 1.0, year: list[float] | None = Query(default=None), s=Depends(db)):
        if not 0.1 <= tolerance <= 5:
            raise HTTPException(422, "Tolerance must be between 0.1 and 5 degrees.")
        years = [y for y in (year or []) if sky.MIN_YEAR <= y <= sky.MAX_YEAR][:3]
        return gazetteer.orientation_check(get_site(s, site_id), tolerance, years)

    # ---------------- sky engine
    @app.get("/api/sky")
    def sky_info():
        cat = sky.catalogue()
        return {"stars": [{"name": n, "vmag": v.get("vmag")} for n, v in cat["stars"].items()], "sites": sky.SITES,
                "source": cat["source"], "min_year": sky.MIN_YEAR, "max_year": sky.MAX_YEAR, "deep_before": sky.DEEP_BEFORE,
                "catalogues": {c: starcat.info(c) for c in starcat.CATALOGUES}, "earth_model_sources": deeptime.SOURCES}

    @app.get("/api/sky/precession")
    def sky_precession(from_year: float = Query(default=-12999, allow_inf_nan=False), to_year: float = Query(default=3000, allow_inf_nan=False),
                       at: float | None = Query(default=None, allow_inf_nan=False)):
        if to_year - from_year > 60_000:
            raise HTTPException(422, "Ask for at most 60,000 years of the wheel at a time.")
        return sky.precession(from_year, to_year, at=at)

    @app.post("/api/sky/compute")
    def sky_compute(body: SkyIn):
        return sky.compute(body.lat, body.year, body.horizon_alt, body.stars, body.refraction, body.catalogue, body.mag_limit, body.limit)

    @app.post("/api/sky/when")
    def sky_when(body: SkyWhenIn):
        return sky.when(body.star, body.lat, body.quantity, body.target, body.side, body.from_year, body.to_year,
                        horizon_alt=body.horizon_alt, culmination=body.culmination, catalogue=body.catalogue)

    @app.post("/api/sky/matches")
    def sky_matches(body: SkyMatchIn):
        args = dict(tolerance=body.tolerance, side=body.side, horizon_alt=body.horizon_alt, max_vmag=body.max_vmag, catalogue=body.catalogue)
        window = sky.baseline_window(body.year)
        cat = body.catalogue or ("full" if sky.is_deep(body.year) else "classic")
        args["catalogue"] = cat
        return {"matches": sky.matches(body.lat, body.year, body.quantity, body.value, **args),
                "baseline": sky.baseline(body.lat, body.quantity, body.value, **args, **window)}

    @app.post("/api/sky/alignment")
    def sky_alignment(body: AlignmentIn):
        return sky.alignment_check(body.model_dump())

    if FRONTEND_DIR.exists():
        app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="ui")
    return app
