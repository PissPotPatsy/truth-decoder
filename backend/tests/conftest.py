import json
import os
from pathlib import Path

# Tests load only the researched site list and never refresh public databases over the network.
os.environ.setdefault("TD_SITES_SEED", "curated")
os.environ.setdefault("TD_SITES_REFRESH_DAYS", "0")
os.environ.setdefault("TD_SUBJECTS_CHECK_DAYS", "0")

import pytest

from app.config import Settings
from app.db import init_db, make_engine, make_session_factory
from app.embed import HashEmbedder
from app.llm import FakeLLM
from app.seed import seed

GOLD_PATH = Path(__file__).resolve().parents[1] / "seed" / "gold_set.json"


@pytest.fixture(scope="session")
def gold():
    return json.loads(GOLD_PATH.read_text(encoding="utf-8"))


@pytest.fixture
def settings():
    return Settings.from_env(overrides={"database_url": "sqlite://", "llm_mode": "fake"})


@pytest.fixture
def embedder():
    return HashEmbedder()


@pytest.fixture
def llm():
    return FakeLLM()


@pytest.fixture
def session(gold, embedder):
    engine = make_engine("sqlite://")
    init_db(engine)
    Session = make_session_factory(engine)
    s = Session()
    seed(s, gold, embedder=embedder)
    yield s
    s.close()
