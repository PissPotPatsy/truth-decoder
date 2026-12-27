"""The view-only copy in a real browser, served as its host serves it: plain files, a strict content policy, a sandboxed
frame. Build it first; this is not part of the normal run.

    python tools/build_web_view.py --out /tmp/view/dist
    TD_BROWSER_TESTS=1 TD_BROWSER_VIEW=/tmp/view/dist python -m pytest tests/browser/test_web_view.py -q
"""
import functools
import http.server
import json
import os
import re
import threading
from pathlib import Path

import pytest

DIST = Path(os.environ.get("TD_BROWSER_VIEW") or "")
if os.environ.get("TD_BROWSER_TESTS") != "1" or not (DIST / "webview.js").is_file():
    pytest.skip("set TD_BROWSER_TESTS=1 and TD_BROWSER_VIEW to a built copy to run these", allow_module_level=True)
sync_api = pytest.importorskip("playwright.sync_api")

CDN = "https://cdnjs.cloudflare.com https://cdn.jsdelivr.net https://unpkg.com"
POLICY = (f"default-src 'none'; script-src 'self' 'unsafe-inline' blob: {CDN}; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com {CDN}; font-src data: https://fonts.gstatic.com {CDN}; "
          "img-src 'self' data: blob:; media-src 'self' data: blob:; connect-src 'self'; worker-src 'self' blob:; frame-src 'self'; base-uri 'none'; form-action 'none'")
FRAME = '<!doctype html><title>Host</title><style>body,html{margin:0;height:100%}iframe{border:0;width:100%;height:100%;display:block}</style><iframe id="f" sandbox="allow-scripts allow-same-origin" src="/index.html"></iframe>'
ROUTES = ["", "dashboard", "dashboard-rivals", "claims", "claim-CLM-SPHINX-001", "decode", "anomalies", "anomalies-ANOM-PYRAMID-SHAFTS", "sky", "sites", "sites-SITE-Q39671", "sites-OBJ-Q182324", "constellation",
          "coincidence", "lexicon", "skills", "models", "search", "search-sphinx", "subject-sphinx", "library", "library-claims", "library-people", "library-person-graham-hancock", "library-find-azores",
          "library-about-CLM-SPHINX-001--2f-alternative", "claim-CLM-SI-HIDES", "measurements", "measurements-stones", "measurements-wear", "measurements-place-great-pyramid-of-khufu", "measurements-place-hal-saflieni-hypogeum"]
SIZES = {390: 844, 768: 1024, 1366: 768, 1440: 900}


class Host(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/frame":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(FRAME.encode())
        else:
            super().do_GET()

    def end_headers(self):
        if self.path != "/frame":
            self.send_header("Content-Security-Policy", POLICY)
        super().end_headers()

    def log_message(self, *_):
        pass


@pytest.fixture(scope="module")
def base():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Host, directory=DIST))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader"], executable_path=os.environ.get("TD_BROWSER_CHROME") or None)
        yield b
        b.close()


class Tab:
    def __init__(self, browser, base, width=1440, scheme="dark", theme=None):
        self.base, self.errors, self.asked = base, [], []
        self.context = browser.new_context(viewport={"width": width, "height": SIZES[width]}, has_touch=width < 800, is_mobile=width < 800, color_scheme=scheme)
        self.context.route("**/*", lambda r: r.continue_() if r.request.url.startswith((base, "data:", "blob:")) else r.abort())
        self.page = self.context.new_page()
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" and "ERR_FAILED" not in m.text else None)
        self.page.on("request", lambda r: self.asked.append(r.url))
        if theme:
            self.context.add_init_script(f"document.addEventListener('DOMContentLoaded', () => {{ document.documentElement.dataset.theme = {theme!r} }})")

    def open(self, slug=""):
        self.page.goto("about:blank")
        self.page.goto(f"{self.base}/index.html" + (f"#{slug}" if slug else ""))
        return self.settle()

    def until(self, true, timeout=60):
        """Wait for it, asking from outside the page: the policy allows no eval inside."""
        for _ in range(timeout * 10):
            if self.page.evaluate(true):
                return
            self.page.wait_for_timeout(100)
        pytest.fail(f"never: {true}")

    def settle(self):
        self.page.wait_for_selector("#view h1")
        self.until("!document.querySelector('#view').hasAttribute('aria-busy') && !/^(Loading|Searching|Computing|Looking)\\.$/m.test(document.querySelector('#view').innerText)")
        return self.page


@pytest.fixture
def tab(browser, base, request):
    t = Tab(browser, base, **getattr(request, "param", {}))
    yield t
    t.context.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", SIZES)
def test_every_page(browser, base, width, scheme):
    t = Tab(browser, base, width, scheme)
    shots = os.environ.get("TD_BROWSER_SHOTS")
    try:
        for slug in ROUTES:
            page = t.open(slug)
            assert "Can't" not in page.inner_text("#view h1"), slug
            found = page.evaluate("""() => {
              const seen = (e) => e.checkVisibility();
              return { wide: document.documentElement.scrollWidth - innerWidth,
                dead: [...document.querySelectorAll('a[href^="/api"], a[href^="#/"], a[download], a[target], a[href="#"], button:disabled, input:disabled, select:disabled')].filter(seen).map((e) => e.outerHTML.slice(0, 120)),
                app: (document.querySelector('#view').innerText.match(/needs? the app/g) || []).length,
                words: document.querySelector('#view').innerText.match(/undefined|NaN|\\[object|TD_[A-Z]|fake:|127\\.0\\.0\\.1:8891|localhost/g) };
            }""")
            assert found["wide"] <= 0, (slug, found)
            assert not found["dead"], (slug, found["dead"])
            assert not found["words"], (slug, found["words"])
            assert found["app"] <= 1 or slug in ("subject-sphinx", "decode"), (slug, found["app"])
            if shots and slug in ("", "claim-CLM-SPHINX-001", "sites", "sites-SITE-Q39671", "sky", "search-sphinx", "models", "constellation", "library", "decode", "dashboard"):
                page.wait_for_timeout(1500)
                page.screenshot(path=f"{shots}/{slug or 'home'}-{width}-{scheme}.png", full_page=False)
        assert not t.errors, t.errors[:5]
        assert not [u for u in t.asked if "/api/" in u or not u.startswith((base, "data:", "blob:", "about:", "https://fonts."))]
    finally:
        t.context.close()


def test_the_first_page_is_light(tab):
    tab.open()
    mine = [u for u in tab.asked if u.startswith(tab.base)]
    assert not [u for u in mine if re.search(r"atlas|library\.json|three|records|search\.json", u)]
    assert sum((DIST / u.removeprefix(tab.base + "/")).stat().st_size for u in mine) < 700_000


def test_addresses_are_plain_and_back_works(tab):
    page = tab.open()
    page.click(".nav a[data-nav=sites]")
    tab.settle()
    page.click("#st-list a >> nth=0")
    page.wait_for_selector(".site-page")
    here = page.evaluate("location.hash")
    assert re.fullmatch(r"#[A-Za-z0-9-]+", here), here
    page.fill("#find-q", "Göbekli Tepe & co?")
    page.press("#find-q", "Enter")
    tab.until("document.querySelector('#view h1').textContent.startsWith('Search:')")
    assert re.fullmatch(r"#[A-Za-z0-9-]+", page.evaluate("location.hash"))
    assert page.inner_text("#view h1") == "Search: Göbekli Tepe & co?"
    page.go_back()
    page.wait_for_selector(".site-page")
    assert page.evaluate("location.hash") == here
    page.go_back()
    page.wait_for_selector("#site-map")
    page.go_forward()
    page.wait_for_selector(".site-page")
    page.reload()
    page.wait_for_selector(".site-page")
    # An address in the app's own form still opens, and turns plain.
    page.evaluate("location.hash = '#/library/person/graham-hancock'")
    tab.until("document.querySelector('#view h1').textContent === 'Graham Hancock'")
    assert page.evaluate("location.hash") == "#library-person-graham-hancock"
    assert not tab.errors


def test_in_the_hosts_frame(tab):
    page = tab.page
    page.goto(f"{tab.base}/frame")
    f = page.frame_locator("#f")
    f.locator("#view h1").wait_for()
    f.locator(".nav a[data-nav=claims]").click()
    f.locator("#claim-heading").wait_for()
    f.locator(".nav a[data-nav=coincidence]").click()
    f.locator("#coin-run").click()
    f.locator("#coin-out .hist").wait_for(timeout=60_000)
    f.locator(".nav a[data-nav=constellation]").click()
    f.locator("#c-stage canvas").wait_for(timeout=60_000)
    page.evaluate("history.back()")
    f.locator("#coin-run").wait_for()
    assert not tab.errors, tab.errors


@pytest.mark.parametrize("tab", [{"width": 390}], indirect=True)
def test_the_map_by_touch(tab):
    page = tab.open("sites")
    tab.until("document.querySelector('#st-count').textContent.includes('match')")
    page.click('[data-zoom="europe"]')
    page.locator("#site-map").scroll_into_view_if_needed()
    spot = page.evaluate("""() => {
      const cv = document.querySelector('#site-map'), r = cv.getBoundingClientRect(), p = state.sitePoints;
      for (let i = 0; i < p.id.length; i++) { const [x, y] = siteProject(p.lon[i], p.lat[i]); if ((p.f[i] & 1) && x > 30 && y > 30 && x < r.width - 30 && y < r.height - 30) return [r.left + x, r.top + y]; }
    }""")
    k = page.evaluate("state.siteMap.k")
    cdp = tab.context.new_cdp_session(page)
    finger = lambda kind, *pts: cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": x, "y": y, "id": i} for i, (x, y) in enumerate(pts)]})  # noqa: E731
    x, y = spot
    finger("touchStart", (x - 20, y), (x + 20, y))
    for d in (30, 45, 60):
        finger("touchMove", (x - d, y), (x + d, y))
    finger("touchEnd")
    assert page.evaluate("state.siteMap.k") > k * 1.5
    page.click('[data-zoom="europe"]')
    spot = page.evaluate("""() => { const cv = document.querySelector('#site-map'), r = cv.getBoundingClientRect(), p = state.sitePoints;
      for (let i = 0; i < p.id.length; i++) { const [x, y] = siteProject(p.lon[i], p.lat[i]); if ((p.f[i] & 1) && x > 30 && y > 30 && x < r.width - 30 && y < r.height - 30) return [r.left + x, r.top + y]; } }""")
    page.touchscreen.tap(*spot)
    page.wait_for_selector(".site-page")
    assert not tab.errors


def test_by_keyboard(tab):
    page = tab.open("sites")
    page.focus("#site-map")
    before = page.evaluate("({ ...state.siteMap })")
    page.keyboard.press("+")
    page.keyboard.press("ArrowRight")
    after = page.evaluate("({ ...state.siteMap })")
    assert after["k"] > before["k"] and after["lon"] != before["lon"]
    page.focus("#st-q")
    page.keyboard.type("newgrange")
    tab.until("document.querySelector('#st-list').textContent.includes('Newgrange')")
    page.focus("#st-list a")
    page.keyboard.press("Enter")
    page.wait_for_selector(".site-page")
    assert page.evaluate("document.activeElement.tagName") == "H1"
    assert not tab.errors


def test_the_sky(tab):
    page = tab.open("sky")
    tab.until("document.querySelector('#sk-status').textContent.startsWith('Computed')")
    assert not page.query_selector("#wh-go, #mt-go")
    page.fill("#sk-year", "2487 BC")
    page.click("#sk-go")
    page.wait_for_selector("#sk-out .flag")
    assert "nearest to 2487 BC" in page.inner_text("#sk-out .flag")
    page.fill("#sk-year", "100000 BC")
    page.click("#sk-go")
    page.wait_for_selector("#sk-deep .deep-panel")
    assert "100,000 BC" in page.inner_text("#sk-stars h2")
    page.fill("#sk-year", "17000 BC")
    page.click("#sk-go")
    tab.until("document.querySelector('#sk-status').textContent.includes('17000 BC')")
    page.fill("#sk-find", "Newgrange")
    tab.until("document.querySelector('#sk-find-list').children.length > 0")
    assert not tab.errors


def test_wear_shows_the_records_and_says_the_sums_need_the_app(tab):
    page = tab.open("measurements-wear")
    text = page.inner_text("#view")
    assert text.count("needs the app") == 1
    assert not page.query_selector("#ms-form, [data-preset]")
    assert "tested on" in page.inner_text("#mw-record").lower()
    assert "field records" in text
    assert not tab.errors, tab.errors


def test_a_file_that_does_not_load_says_so(tab):
    tab.context.route("**/data/lexicon.json", lambda r: r.abort())
    page = tab.open("lexicon")
    assert page.inner_text("#view .error") == "This part didn't load. Check your connection, then try again."
    assert "uvicorn" not in page.inner_text("#view")
    tab.context.unroute("**/data/lexicon.json")
    page.evaluate("render()")
    page.wait_for_selector(".lexicon li")


@pytest.mark.parametrize("tab", [{"scheme": "light", "theme": "dark"}, {"scheme": "dark", "theme": "light"}], indirect=True)
def test_the_hosts_theme_wins(tab, request):
    page = tab.open("sites")
    theme = page.evaluate("document.documentElement.dataset.theme")
    assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--ground').trim()") == {"dark": "#0E1838", "light": "#E6EAF3"}[theme]


def test_nothing_private_in_the_files():
    for f in DIST.rglob("*"):
        if f.suffix in (".json", ".html"):
            text = f.read_text(encoding="utf-8")
            assert not re.search(r"localhost|127\.0\.0\.1:(?!8765)|/home/|/root/|/tmp/|_API_KEY|TD_[A-Z]|fake:", text), f
            if f.suffix == ".json":
                json.loads(text)
