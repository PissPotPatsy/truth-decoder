"""The pages in a real browser. Not part of the normal run: it needs Playwright and Chromium, and takes about a minute.

    TD_BROWSER_TESTS=1 python -m pytest tests/browser -q

It starts its own server on a scratch database. Set TD_BROWSER_BASE=http://127.0.0.1:8765 to use one that's running
(the test adds a site and an anomaly to it)."""
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

if os.environ.get("TD_BROWSER_TESTS") != "1":
    pytest.skip("set TD_BROWSER_TESTS=1 to run the browser tests", allow_module_level=True)
sync_api = pytest.importorskip("playwright.sync_api")

BACKEND = Path(__file__).resolve().parents[2]
CLAIM_A, CLAIM_B = "CLM-SPHINX-001", "CLM-ORTH-SPHINX"
ROUTES = ["", "dashboard", "claims", f"claim/{CLAIM_A}", "decode", "anomalies", "anomalies/ANOM-PYRAMID-SHAFTS", "sky", "sites",
          "sites/SITE-Q39671", "constellation", "coincidence", "lexicon", "skills", "models", "search", "search/sphinx", "subject/sphinx",
          "library", "library/claims", "library/people", "library/person/randall-carlson", f"library/about/{CLAIM_A}/alternative"]
OUTSIDE = {"wikipedia": {"title": "Great Sphinx of Giza", "description": "Statue in Egypt", "extract": "A limestone statue.",
                         "url": "https://en.wikipedia.org/wiki/Great_Sphinx_of_Giza",
                         "thumbnail": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/f6/Sphinx.jpg/330px-Sphinx.jpg"},
           "papers": [], "errors": {"independent": "429 for url https://zenodo.org/api/records?" + "q=sphinx" * 20}, "sources": {"independent": "Zenodo"}}


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    if os.environ.get("TD_BROWSER_BASE"):
        yield os.environ["TD_BROWSER_BASE"].rstrip("/")
        return
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    db = tmp_path_factory.mktemp("browser") / "td.db"
    env = {**os.environ, "TD_DATABASE_URL": f"sqlite:///{db}", "TD_LLM_MODE": "fake", "TD_SITES_SEED": "curated",
           "TD_SITES_REFRESH_DAYS": "0", "TD_SUBJECTS_CHECK_DAYS": "0"}
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:create_app", "--factory", "--port", str(port)],
                              cwd=BACKEND, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(f"{url}/api/health", timeout=2)
                break
            except OSError:
                time.sleep(0.5)
        else:
            pytest.fail("the server didn't start")
        yield url
    finally:
        server.terminate()
        server.wait(20)


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader"])
        yield b
        b.close()


class Tab:
    """A page that never leaves this machine, with the errors it met and a way to hold replies back."""

    def __init__(self, browser, base, width=1440, height=900):
        self.base, self.errors, self.held = base, [], []
        self.context = browser.new_context(viewport={"width": width, "height": height}, has_touch=width < 800, is_mobile=width < 800)
        self.context.route("**/*", lambda r: r.continue_() if r.request.url.startswith((base, "data:", "blob:")) else r.abort())
        self.context.route("**/api/subject/outside**", lambda r: r.fulfill(json=OUTSIDE))
        self.page = self.context.new_page()
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" and "ERR_FAILED" not in m.text else None)

    def open(self, route, h1=True):
        self.page.goto("about:blank")
        self.page.goto(f"{self.base}/#/{route}" if route else f"{self.base}/")
        if h1:
            self.page.wait_for_selector("#view h1")
        return self.page

    def go(self, route):
        self.page.evaluate("h => { location.hash = h }", f"#/{route}")

    def hold(self, pattern):
        self.context.route(re.compile(pattern), lambda r: self.held.append(r))

    def wait_held(self, n=1):
        for _ in range(100):
            if len(self.held) >= n:
                return
            self.page.wait_for_timeout(50)
        pytest.fail("the request never came")

    def release(self, **reply):
        for r in self.held:
            r.fulfill(**reply) if reply else r.continue_()
        self.held.clear()
        self.page.wait_for_timeout(700)

    def heading(self):
        return self.page.inner_text("#view h1")


@pytest.fixture
def tab(browser, base):
    t = Tab(browser, base)
    yield t
    t.context.close()


@pytest.fixture
def phone(browser, base):
    t = Tab(browser, base, 390, 844)
    yield t
    t.context.close()


def test_a_late_page_does_not_replace_the_one_you_moved_on_to(tab):
    tab.open("lexicon")
    tab.hold(r"/api/dashboard$")
    tab.go("dashboard")
    tab.wait_held()
    tab.go("models")
    tab.page.wait_for_selector("#view h1:has-text('models')", timeout=5000)
    tab.release()
    assert "models" in tab.heading()
    assert tab.errors == []


def test_a_late_claim_does_not_show_under_another(tab):
    page = tab.open("claims")
    tab.hold(rf"/api/claims/{CLAIM_A}$")
    tab.go(f"claim/{CLAIM_A}")
    tab.wait_held()
    tab.go(f"claim/{CLAIM_B}")
    page.wait_for_timeout(500)
    tab.release()
    text = page.evaluate("id => state.claims.find((c) => c.claim_id === id).text", CLAIM_B)
    assert tab.heading() == text


def test_search_results_for_one_claim_never_reach_another(tab):
    page = tab.open(f"claim/{CLAIM_A}")
    page.wait_for_selector("#gather summary")
    page.evaluate("document.getElementById('gather').open = true")
    tab.hold(r"/scout$")
    page.click("#scout-btn")
    tab.wait_held()
    tab.go(f"claim/{CLAIM_B}")
    page.wait_for_function("id => document.querySelector('#view h1')?.textContent === state.claims.find((c) => c.claim_id === id).text", arg=CLAIM_B)
    tab.release(json={"candidates": [{"title": "PAPER FOR THE FIRST CLAIM", "kind": "peer_review"}], "queries": [], "notes": []})
    assert "PAPER FOR THE FIRST CLAIM" not in page.text_content("#view")


def test_slow_outside_sources_do_not_hold_up_the_page(tab):
    page = tab.open("lexicon")
    tab.hold(r"/api/subject/outside")
    tab.go("subject/sphinx")
    page.wait_for_selector("text=Asking Wikipedia", timeout=3000)
    page.wait_for_timeout(500)
    page.click(".nav a[data-nav=models]", timeout=3000)
    page.wait_for_selector("#view h1:has-text('models')", timeout=3000)
    tab.release()
    assert "models" in tab.heading()


def test_a_slow_page_says_it_is_loading(tab):
    page = tab.open("lexicon")
    tab.hold(r"/api/anomalies$")
    tab.go("anomalies")
    page.wait_for_selector("#view h1:has-text('Anomalies')", timeout=3000)
    assert "Loading" in page.inner_text("#view")
    tab.release()
    assert tab.heading() == "The anomaly ledger"
    assert page.evaluate("document.activeElement.tagName") == "H1"


def test_a_slow_page_does_not_take_the_focus_from_the_search_box(tab):
    page = tab.open("lexicon")
    tab.hold(r"/api/anomalies$")
    tab.go("anomalies")
    tab.wait_held()
    page.focus("#find-q")
    page.keyboard.type("sph")
    tab.release()
    page.keyboard.type("inx")
    assert page.input_value("#find-q") == "sphinx"


@pytest.mark.parametrize("kind", ["tab", "phone"])
def test_every_route_has_a_title_fits_and_is_free_of_errors(request, kind):
    t = request.getfixturevalue(kind)
    titles = {}
    for route in ROUTES:
        page = t.open(route)
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(300)
        assert t.errors == [], route
        titles[route] = page.title()
        wide, window = page.evaluate("[document.documentElement.scrollWidth, innerWidth]")
        assert wide <= window, f"{route} is {wide} px wide in a {window} px window"
    assert titles[""] == "Truth-Decoder"
    assert all(v.endswith(" | Truth-Decoder") for k, v in titles.items() if k)
    assert len({v for k, v in titles.items() if k not in ("claims", "decode")}) == len(ROUTES) - 2


def test_the_skip_link_stays_on_the_page(tab):
    page = tab.open("lexicon")
    page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    page.wait_for_timeout(300)
    assert page.evaluate("location.hash") == "#/lexicon"
    assert page.evaluate("document.getElementById('view').contains(document.activeElement)")


@pytest.mark.parametrize("route, target", [("dashboard/rivals", "#rivals-h"), ("anomalies/ANOM-PYRAMID-SHAFTS", "details[open] summary"), ("decode", "#decode-text")])
def test_a_link_into_a_page_lands_on_its_target(tab, route, target):
    page = tab.open("")
    tab.go(route)
    page.wait_for_selector(target)
    page.wait_for_timeout(900)
    assert page.evaluate("s => document.activeElement === document.querySelector(s)", target)
    top = page.evaluate("s => document.querySelector(s).getBoundingClientRect().top", target)
    assert 0 <= top < 700


def test_going_back_returns_to_the_same_place(tab):
    page = tab.open("lexicon")
    page.evaluate("scrollTo(0, 600)")
    page.wait_for_timeout(100)
    tab.go("models")
    page.wait_for_selector("#view h1:has-text('models')")
    assert page.evaluate("scrollY") == 0
    page.go_back()
    page.wait_for_selector("#view h1:has-text('Esoteric terms')")
    page.wait_for_timeout(200)
    assert abs(page.evaluate("scrollY") - 600) < 5


def test_a_double_click_logs_one_anomaly(tab):
    page = tab.open("anomalies")
    count = lambda: page.evaluate("fetch('/api/anomalies').then((r) => r.json()).then((d) => d.anomalies.length)")
    before = count()
    page.evaluate("document.getElementById('log').open = true")
    page.fill("#lg-title", "Browser test anomaly")
    page.fill("#lg-obs", "Something was seen twice by one mouse.")
    page.dblclick("#log-add")
    page.wait_for_timeout(1200)
    assert count() == before + 1
    assert tab.errors == []


def test_a_bare_https_source_link_does_not_lock_a_site(tab):
    page = tab.open("lexicon")
    record = page.evaluate("fetch('/api/sites/SITE-Q39671').then((r) => r.json())")
    record["alternative_dates"] = [{"label": "9000 BC", "source": {"url": "https://"}}]
    record["alternative_readings"] = [{"summary": "A reading somebody added.", "source": {"url": "https://example.org/x"}}]
    tab.context.route("**/api/sites/SITE-Q39671", lambda r: r.fulfill(json=record))
    tab.go("sites/SITE-Q39671")
    page.wait_for_selector("text=9000 BC", timeout=5000)
    assert "A reading somebody added." in page.inner_text("#view")


def test_the_map_moves_by_keyboard_and_the_page_scrolls_under_a_finger(phone):
    page = phone.open("sites")
    page.wait_for_function("() => state.sitePoints")
    lon = page.evaluate("state.siteMap.lon")
    page.focus("#site-map")
    for key in ("+", "+", "ArrowRight"):
        page.keyboard.press(key)
    assert page.evaluate("state.siteMap.lon") > lon
    page.evaluate("document.getElementById('site-map').scrollIntoView({ block: 'center' })")
    page.wait_for_timeout(200)
    box, before = page.locator("#site-map").bounding_box(), page.evaluate("scrollY")
    x, y, cdp = box["x"] + 100, box["y"] + box["height"] * 0.7, phone.context.new_cdp_session(page)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
    for i in range(1, 13):
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x, "y": y - 12 * i}]})
        page.wait_for_timeout(16)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    page.wait_for_timeout(500)
    assert page.evaluate("scrollY") > before + 50
    assert page.evaluate("location.hash") == "#/sites"


def test_the_site_count_survives_a_slow_map(tab):
    page = tab.open("lexicon")
    tab.hold(r"/api/sites/points")
    tab.go("sites")
    tab.wait_held()
    page.wait_for_selector("#st-list li a")
    page.wait_for_timeout(500)
    assert "sites match" in page.inner_text("#st-count")
    tab.release()
    page.wait_for_function("() => state.sitePoints")


def test_the_coincidence_test_runs_off_the_page_and_stops_when_you_leave(tab):
    page = tab.open("coincidence")
    page.fill("#coin-text", "\n".join(f"v{i} = {3.7 + i * 1.31}" for i in range(14)) + "\nHeight = tall")
    page.check("#coin-shift")
    page.select_option("#coin-sims", "10000")
    page.click("#coin-run")
    page.wait_for_timeout(150)
    assert "Running" in page.inner_text("#coin-status")
    assert len(page.workers) == 1
    tab.go("lexicon")
    page.wait_for_selector("#view h1:has-text('Esoteric terms')", timeout=2000)
    for _ in range(50):  # Chromium allows a stopped worker two seconds to wind down
        if not page.workers:
            break
        page.wait_for_timeout(100)
    assert page.workers == []
    tab.go("coincidence")
    page.wait_for_selector("#coin-run")
    page.fill("#coin-text", "Rise = 14\nRun = 11\nHeight = tall")
    page.click("#coin-run")
    page.wait_for_selector(".hist", timeout=15000)
    assert "Height = tall" in page.inner_text("#coin-out")
    assert tab.errors == []


def test_wikipedia_text_and_photo_carry_their_credit(tab):
    page = tab.open("subject/sphinx")
    page.wait_for_selector(".sj-wiki")
    assert "CC BY-SA" in page.inner_text(".sj-wiki")
    assert page.locator('.sj-wiki a[href="https://commons.wikimedia.org/wiki/File:Sphinx.jpg"]').count() == 1
    tab.go("sites")
    assert page.wait_for_selector('.site-map-wrap a[href="https://www.openstreetmap.org/copyright"]')


def test_a_stalled_font_server_does_not_hold_back_the_page(browser, base):
    context = browser.new_context()
    held = []
    context.route("**/*fonts.g*/**", lambda r: held.append(r))
    page = context.new_page()
    try:
        page.goto(f"{base}/", wait_until="commit")
        page.wait_for_function("() => performance.getEntriesByName('first-contentful-paint').length", timeout=8000)
        assert held, "the fonts were never asked for"
        for r in held:
            r.fulfill(content_type="text/css", body="")
        held.clear()
        page.wait_for_function("() => document.getElementById('fonts').media === 'all'", timeout=5000)
    finally:
        for r in held:
            r.abort()
        context.close()


def test_a_verdict_with_no_grade_and_a_sun_below_the_horizon_still_draw(tab):
    page = tab.open("lexicon")
    claim = page.evaluate(f"fetch('/api/claims/{CLAIM_A}').then((r) => r.json())")
    claim["latest"].update(status="needs_review", grade=None, confidence=None, needs_review=True, judged_by="fake:judge")
    claim["last_graded"] = None
    tab.context.route(f"**/api/claims/{CLAIM_A}", lambda r: r.fulfill(json=claim))
    tab.go(f"claim/{CLAIM_A}")
    page.wait_for_selector("text=The last answer failed its checks")
    assert page.inner_text(".grade-name") == "Not graded"
    claim["last_graded"] = {"grade": "speculative", "confidence": 0.4, "version": 1, "judged_by": "fake:judge", "status": "graded"}
    page.reload()
    page.wait_for_selector(".grade-name:has-text('Speculative')")
    assert "The last answer failed its checks" in page.inner_text("#detail")

    def polar_night(route):
        reply = route.fetch()
        data = reply.json()
        data["sun"]["december_solstice"]["noon_altitude"] = None
        route.fulfill(json=data)
    tab.context.route("**/api/sky/compute", polar_night)
    tab.go("sky")
    page.wait_for_selector("#sk-out td:has-text('Below the horizon')")
    assert tab.errors == []


def test_decoder_results_name_near_matches_and_failures(tab):
    page = tab.open("decode")
    page.wait_for_selector("#claim-heading")
    tab.context.route("**/api/decode", lambda r: r.fulfill(json={"claims": [
        {"claim_id": CLAIM_A, "text": "No lost builders.", "matched": False, "verdict": None,
         "similar_to": {"claim_id": CLAIM_B, "text": "Lost <b>builders</b>.", "score": 0.9}},
        {"claim_id": CLAIM_B, "text": "Second claim.", "matched": False, "verdict": None, "error": "The model didn't answer"}]}))
    page.fill("#decode-text", "No lost builders. Second claim.")
    page.click("#decode-btn")
    page.wait_for_selector("#decode-results li")
    first, second = page.locator("#decode-results li").all_inner_texts()
    assert "Close to a claim on file: Lost <b>builders</b>." in first and "its own verdict" in first
    assert "Not graded: The model didn't answer." in second


def test_the_library_can_be_searched_and_filtered_on_a_phone(phone):
    page = phone.open("library")
    page.wait_for_selector("#lib-list h3")
    whole = page.inner_text("#lib-count")
    page.fill("#lib-q", "gobekli")  # no accents typed
    page.wait_for_function("t => document.getElementById('lib-count').textContent !== t", arg=whole)
    assert "best match first" in page.inner_text("#lib-count")
    page.select_option("#lib-side", "mainstream")
    page.wait_for_function("() => [...document.querySelectorAll('#lib-list .site-status:first-child')].every((x) => x.textContent === 'Mainstream')")
    page.fill("#lib-q", "zzqx")
    page.wait_for_selector("#lib-count:has-text('Nothing in the library matches')")
    page.fill("#lib-q", "")
    page.select_option("#lib-side", "")
    page.wait_for_selector("#lib-more:not([hidden])")
    page.click("#lib-more")
    page.wait_for_function("() => document.querySelectorAll('#lib-list > li').length === 60")
    assert page.evaluate("document.activeElement.closest('li') === document.querySelectorAll('#lib-list > li')[30]")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert "Not read yet" in page.inner_text("#lib-list") and phone.errors == []


def test_a_library_claim_shows_both_answers_and_goes_to_decode_without_running(tab):
    page = tab.open("library/person/randall-carlson")
    card = page.locator(".lib-claim", has_text="ice dam").first
    assert "Best reply" in card.inner_text() and "The answer to it" in card.inner_text()
    text = card.locator(".lib-claim-text").inner_text()
    asked = []
    page.on("request", lambda r: asked.append(r.url) if r.url.endswith("/api/decode") else None)
    card.locator("[data-lib-decode]").click()
    page.wait_for_selector("#decode-text")
    page.wait_for_timeout(400)
    assert page.input_value("#decode-text") == text and asked == []
    assert page.evaluate("document.activeElement.id") == "decode-text" and tab.errors == []


def test_a_claim_page_lists_more_in_the_library_by_side(tab):
    page = tab.open(f"claim/{CLAIM_A}")
    page.wait_for_selector("#in-library:not([hidden])")
    sides = page.locator("#in-library section")
    assert sides.nth(0).locator("h3").inner_text() == "From the alternative side"
    assert all(1 <= sides.nth(i).locator("li").count() <= 5 for i in range(sides.count()))
    sides.nth(0).locator("a:has-text('See all')").click()
    page.wait_for_selector(".lib-about")
    page.wait_for_selector("#lib-list h3")
    assert page.input_value("#lib-side") == "alternative" and tab.errors == []


def test_the_search_page_finds_people_in_the_library(tab):
    page = tab.open("search/carlson")
    page.click("a:has(.sl-name:text-is('Randall Carlson'))")
    page.wait_for_selector("h2:has-text('Who they work with')")
    assert tab.heading() == "Randall Carlson" and tab.errors == []


def test_a_measurement_that_cannot_be_read_is_not_saved(tab):
    page = tab.open("sites/SITE-Q39671")
    sent = []
    page.on("request", lambda r: sent.append(r.post_data_json) if r.url.endswith("/additions") else None)
    page.fill("#sd-feature", "Test axis")
    page.fill("#sd-az", "north-east")
    page.click("#sd-go")
    assert page.get_attribute("#sd-az", "aria-invalid") == "true" and "number" in page.inner_text("#sd-status")
    page.fill("#sd-az", "49,9°")
    page.fill("#sd-hz", "low")
    page.click("#sd-go")
    assert page.get_attribute("#sd-hz", "aria-invalid") == "true" and sent == []
    page.fill("#sd-hz", "")
    page.fill("#sd-az", "")
    page.click("#sd-go")  # a feature with no direction would be lost
    assert page.get_attribute("#sd-az", "aria-invalid") == "true" and sent == []
    page.fill("#sd-az", "49,9°")
    page.fill("#sd-hz", "1.5")
    page.click("#sd-go")
    page.wait_for_selector("#sd-status:has-text('Saved')")
    assert [(o["azimuth_deg"], o["horizon_altitude_deg"]) for o in sent[0]["orientations"]] == [(49.9, 1.5)]
    assert tab.errors == []


def test_an_object_with_an_unreadable_position_is_not_added(tab):
    page = tab.open("sites")
    page.select_option("#sa-cat", "object")
    page.fill("#sa-name", "Test object")
    page.fill("#sa-lat", "51 N")
    page.fill("#sa-lon", "2 W")
    page.click("#sa-go")
    assert page.get_attribute("#sa-lat", "aria-invalid") == "true"
    assert page.evaluate("location.hash") == "#/sites"


def test_both_claims_of_every_rival_pair_show_the_same_library(tab):
    """Neither account gets a page with only one side's reading."""
    page = tab.open("claims")
    pairs = page.evaluate("async () => (await (await fetch('/api/dashboard')).json()).head_to_head.map((d) => [d.alternative.claim_id, d.orthodox.claim_id])")
    assert len(pairs) == 8
    seen = {}
    for claim in [c for pair in pairs for c in pair]:
        tab.go(f"claim/{claim}")
        page.wait_for_function("id => document.getElementById('detail')?.dataset.claim === id", arg=claim)
        page.wait_for_selector("#in-library:not([hidden])")
        titles = page.locator("#in-library li a").all_inner_texts()
        assert len(titles) == len(set(titles))
        seen[claim] = page.inner_text("#in-library")
    for alternative, mainstream in pairs:
        assert seen[alternative] == seen[mainstream], (alternative, mainstream)
        assert "From the alternative side" in seen[alternative] and "From the mainstream side" in seen[alternative], alternative


def test_leaving_the_library_on_one_claim_clears_every_filter(tab):
    page = tab.open("claim/CLM-ORTH-RICHAT")
    page.click("#in-library section:first-child a:has-text('See ')")
    page.wait_for_selector(".lib-about")
    assert page.input_value("#lib-side") == "alternative"
    assert page.locator(".lib-about a[href^='#/claim/']").count() == 2
    page.click("text=Show the whole library")
    page.wait_for_selector(".lib-about", state="detached")
    page.wait_for_selector("#lib-list h3")
    assert page.input_value("#lib-side") == "" and page.inner_text("#lib-count").startswith("1,")


def test_a_failed_search_on_a_subject_says_so(tab):
    tab.context.route("**/api/search**", lambda r: r.fulfill(status=500, json={"detail": "The archive is busy."}))
    page = tab.open("subject/sphinx")
    page.wait_for_selector("#sj-atlas:has-text('The archive is busy.')")
    assert "No site or object" not in page.inner_text("#view")


def test_a_claim_opened_on_a_phone_starts_at_its_heading(phone):
    page = phone.open("lexicon")
    phone.go(f"claim/{CLAIM_A}")
    page.wait_for_selector("#claim-heading")
    page.wait_for_timeout(500)
    top = page.evaluate("document.getElementById('claim-heading').getBoundingClientRect().top")
    assert 0 <= top < 300, top
    page.evaluate("scrollTo(0, 2000)")
    page.wait_for_timeout(100)
    was = page.evaluate("scrollY")
    phone.go("lexicon")
    page.wait_for_selector(".lexicon")
    page.go_back()
    page.wait_for_selector("#claim-heading")
    page.wait_for_timeout(700)
    assert abs(page.evaluate("scrollY") - was) < 40
    phone.go("claims")
    page.wait_for_timeout(500)
    assert page.evaluate("scrollY") == 0  # the list itself was asked for


def test_a_slow_or_failed_library_filter_never_leaves_the_old_list_standing(tab):
    page = tab.open("library")
    page.wait_for_selector("#lib-list h3")
    tab.hold(r"/api/library\?.*side=mainstream")
    page.select_option("#lib-side", "mainstream")
    page.wait_for_selector("#lib-count:has-text('Loading.')", timeout=3000)
    tab.release(status=500, json={"detail": "The library can't be read."})
    page.wait_for_selector("#lib-count:has-text(\"can't be read\")")
    assert page.locator("#lib-list > li").count() == 0 and not page.is_visible("#lib-more")


def test_a_claim_with_only_related_evidence_does_not_contradict_itself(tab):
    def new(route):
        d = route.fetch().json()
        item = d["evidence"][0]
        d.update(evidence=[], related=[item], last_graded=None, rivals=[], gold=None)
        d["latest"] = {**d["latest"], "status": "needs_evidence", "grade": None, "confidence": None, "rationale": []}
        route.fulfill(json=d)
    tab.context.route(f"**/api/claims/{CLAIM_A}", new)
    page = tab.open(f"claim/{CLAIM_A}")
    page.wait_for_selector("h3:has-text('Related evidence')")
    text = page.inner_text("#detail")
    assert "Nothing on file supports or opposes it yet." in text and "Nothing on file yet" not in text


def test_a_summary_in_the_library_is_marked_as_the_works_own(tab):
    page = tab.open("library/about/CLM-SPHINX-001")
    page.wait_for_selector("#lib-list h3")
    assert page.locator("#lib-list > li:has-text('What it says:')").count() > 10
