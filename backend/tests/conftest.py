import json
import os
import socket
from pathlib import Path

import dotenv
import pytest

# The owner's settings, keys and proxy must not reach the tests, from the shell or from backend/.env.
# TD_BROWSER_* only switch the browser tests on.
OWN_ENV = Path(__file__).resolve().parents[1] / ".env"
for _k in [k for k in os.environ if k.startswith("TD_") or k.endswith("_API_KEY") or k.lower().endswith("_proxy")]:
    if not _k.startswith("TD_BROWSER_"):
        del os.environ[_k]


def _skip_own_env(real, nothing):
    def read(path=None, *args, **kwargs):
        if kwargs.get("stream") is None and (path is None or Path(path).resolve() == OWN_ENV):
            return nothing()
        return real(path, *args, **kwargs)
    return read


dotenv.load_dotenv = _skip_own_env(dotenv.load_dotenv, lambda: False)
dotenv.dotenv_values = _skip_own_env(dotenv.dotenv_values, dict)

# Tests load only the researched site list and never refresh public databases over the network.
os.environ.update({"TD_SITES_SEED": "curated", "TD_SITES_REFRESH_DAYS": "0", "TD_SUBJECTS_CHECK_DAYS": "0",
                   "TD_ALLOWED_HOSTS": "testserver"})  # the name Starlette's test client calls the app by


class NetworkUsed(RuntimeError):
    pass


ATTEMPTS: list = []


def _local_only(real, address_of):
    def call(*args, **kwargs):
        host = address_of(args)
        if host not in (None, "", "127.0.0.1", "::1", "localhost", b"127.0.0.1", b"localhost"):
            ATTEMPTS.append(host)
            raise NetworkUsed(f"A test tried to reach {host}. Tests must work without the network.")
        return real(*args, **kwargs)
    return call


# Connecting takes (socket, address); a Unix socket's address is a plain path.
socket.socket.connect = _local_only(socket.socket.connect, lambda a: a[1][0] if isinstance(a[1], tuple) else None)
socket.getaddrinfo = _local_only(socket.getaddrinfo, lambda a: a[0] if a else None)

from app.config import Settings
from app.db import init_db, make_engine, make_session_factory
from app.embed import HashEmbedder
from app.llm import FakeLLM
from app.seed import seed

GOLD_PATH = Path(__file__).resolve().parents[1] / "seed" / "gold_set.json"


@pytest.fixture(autouse=True)
def _no_network():
    """Fails the test that used the network, even where the app caught the error."""
    ATTEMPTS.clear()
    yield
    assert not ATTEMPTS, f"This test tried to reach {', '.join(map(str, ATTEMPTS))}"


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
