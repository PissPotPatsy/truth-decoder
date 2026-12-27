"""What ships around the code: notices, ignored files, documented settings and hosts, and the CI file."""
import re
import shutil
import subprocess
from dataclasses import fields
from pathlib import Path

import pytest

from app.config import Settings

ROOT = Path(__file__).resolve().parents[2]


def text(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def test_third_party_notices_credit_every_bundled_source():
    notices = text("THIRD_PARTY_NOTICES.md")
    for name in ("three.js", "Astropy Developers", "Roman", "XHIP", "SIMBAD", "Laskar", "Wikidata", "OpenStreetMap", "Natural Earth", "Wikipedia"):
        assert name in notices, name
    assert 'THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"' in notices  # Astropy's own terms, whole
    assert "THIRD_PARTY_NOTICES.md" in text("README.md")


@pytest.mark.skipif(not shutil.which("git") or not (ROOT / ".git").exists(), reason="needs a git checkout")
def test_git_ignores_files_that_hold_the_owners_data():
    private = ["truth_decoder.db", "backend/truth_decoder.db-journal", "backend/truth_decoder.db-wal", "backend/truth_decoder.db.bak",
               "backend/truth_decoder-20261226.db", "backend/my.sqlite3", ".env", "backend/.env", "backend/.env.txt", "backend/.env.local",
               "backend/sites.csv", "backend/report.json", "backend/mixed.json", "backend/sites.geojson", "backend/model_config.json", "backend/.venv/x"]
    got = subprocess.run(["git", "check-ignore", "--no-index", *private], cwd=ROOT, capture_output=True, text=True).stdout.split()
    assert sorted(got) == sorted(private)
    tracked = subprocess.run(["git", "ls-files", "-ci", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    assert tracked == []  # nothing the app ships is caught by the same patterns


def test_every_setting_is_in_the_example_env():
    example = text("backend/.env.example")
    missing = [f"TD_{f.name.upper()}" for f in fields(Settings) if not re.search(rf"^#? ?TD_{f.name.upper()}=", example, re.M)]
    assert missing == []


def test_every_outside_host_the_app_contacts_is_in_the_reference():
    links_only = {"doi.org", "github.com", "schema.org", "www.openstreetmap.org", "vo.imcce.fr", "www.w3.org", "creativecommons.org", "commons.wikimedia.org",
                  "covers.openlibrary.org", "mci.si.edu"}  # mci.si.edu: a source cited in a comment
    code = "".join(p.read_text(encoding="utf-8") for p in sorted((ROOT / "backend" / "app").rglob("*.py"))) + text("frontend/index.html")
    hosts = set(re.findall(r"https?://([a-z0-9-]+(?:\.[a-z0-9-]+)+)", code)) - links_only
    hosts = {h for h in hosts if not re.match(r"127\.|tauri\.", h)}
    assert len(hosts) > 10
    readme = text("docs/REFERENCE.md")
    assert sorted(h for h in hosts if h not in readme) == []


def test_readme_and_reference_links_pictures_and_headings_exist():
    slug = lambda h: re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-")  # noqa: E731
    outside_code = lambda s: re.sub(r"(?ms)^```.*?^```", "", s)  # noqa: E731
    anchors = lambda p: {slug(h) for h in re.findall(r"(?m)^#+ (.+)$", outside_code(p.read_text(encoding="utf-8")))}  # noqa: E731
    seen = 0
    for name in ("README.md", "docs/REFERENCE.md"):
        page = ROOT / name
        body = outside_code(text(name))
        for target in re.findall(r'src="([^"]+)"', body) + re.findall(r"\]\(([^)\s]+)\)", body):
            if target.startswith("http"):
                continue
            path, _, anchor = target.partition("#")
            file = (page.parent / path).resolve() if path else page
            assert file.exists(), (name, target)
            assert not anchor or anchor in anchors(file), (name, target)
            seen += 1
    assert seen > 40
    used = set(re.findall(r'src="docs/media/([^"]+)"', text("README.md")))
    assert used == {p.name for p in (ROOT / "docs/media").iterdir()}  # no picture missing, none left over


def test_ci_runs_pinned_actions_with_read_access_only():
    ci = text(".github/workflows/ci.yml")
    uses = re.findall(r"uses: (\S+)", ci)
    assert uses and all(re.fullmatch(r"actions/[\w-]+@[0-9a-f]{40}", u) for u in uses)
    assert re.findall(r"permissions:\n((?:  .+\n)+)", ci) == ["  contents: read\n"]
    assert "secrets." not in ci and "pull_request_target" not in ci
