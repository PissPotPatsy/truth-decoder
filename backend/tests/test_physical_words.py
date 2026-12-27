"""What the shipped measurements say: no working notes, hard words explained in place, and every idea credited or owned."""
import json
import re
from pathlib import Path

import pytest

PHYSICAL = Path(__file__).resolve().parents[1] / "seed" / "physical"
FILES = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(PHYSICAL.glob("*.json"))}
CODES = {"id", "key", "url", "qid", "doi", "src", "check", "basis", "kind", "of", "side", "p", "match", "records", "rate_class", "region", "stone_id", "rate_id", "validation", "made"}


def words(o, path=""):
    """Every string a page can show, with where it is. Codes and links are left out."""
    if isinstance(o, dict):
        for k, v in o.items():
            if path.endswith("/decay/rows"):
                yield path, k  # shown as the name of a row
            if k not in CODES:
                yield from words(v, f"{path}/{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from words(v, f"{path}[{i}]")
    elif isinstance(o, str):
        yield path, o


SHOWN = [(name + where, text) for name, data in FILES.items() for where, text in words(data)]

NOTES = [r"\bI (?!-)[a-z]", r"(?i)(?<!-)\b(my|we|our) ", r"(?i)other researcher", r"(?i)\bsearch(es|ed)?\b", r"(?i)\bnot (been )?(read|opened|verified|confirmed|located|reachable|digitised|resolved)\b", r"(?i)\b(pages|parts|lines|sources|anything|source) read\b",
         r"(?i)\bin what\b", r"(?i)\bread (here|as|from the)\b", r"(?i)(couldn't|could not) (be|find|read|open)", r"(?i)\bfetch|page reader|\.xlsx|paywall", r"frequencies_hz|chambers\[\]", r"\b(NULL|CONFLICT|ESTIMATE|UNIT|EVERY|LITTLE|HIGHER|CHOSEN|COMMERCIAL|THAT|NOT|NO|IF|ONLY)\b",
         r"(?i)\b(computed|converted|worked out|counted|recomputed) here\b|\bhere at A=", r"\(read\)|\(secondhand\)|abstract read", r"(?i)see (separate|next) entr|next entries|check the PDF", r"\btoday; |opened today|tile not|MD5|HTTP|bbox",
         r"(?i)use for testing|in the app\b|before bundling|treat as (link|unverified)|this pass"]


@pytest.mark.parametrize("note", NOTES)
def test_no_working_notes_ship(note):
    found = [(w, t) for w, t in SHOWN if re.search(note, t)]
    assert not found, found[:5]


def test_the_check_for_working_notes_would_catch_the_ones_that_shipped():
    for text in ("Struck-stone tests are left to the other researcher.", "Cairn T was not found in the lists I read.", "but I found no published reverberation time", "building acoustics: see the other researcher",
                 "Hz not given in what I read.", "NULL RESULT, kept on purpose.", "Tests may exist in Kolar's 2013 thesis, not read.", "How it was looked for: one combined search only."):
        assert any(re.search(n, text) for n in NOTES), text
    for text in ("Bell I", "Cairn I", "Bronze bells CsM I-X"):
        assert not re.search(NOTES[0], text), text


# A hard word -> what must stand in the same text to explain it. None: never shown.
HARD = {r"\bkarst": "dissolved", r"\bmarly\b": "clay", r"\bcoved\b": "hollowed", r"\bMembers? I": "layer", r"\bcatchment": None, r"36Cl|10Be|26Al|21Ne": None, r"[Cc]osmogenic": None, r"luminescence": "light", r"[Rr]ecession map": None,
        r"\b(RT|RT20|RT60|T60|EDT|C80|D50|STI|SPL)\b": None, r"\bT[123]0\b": "time", r"\bHVSR\b": None, r"\bFFT\b": None, r"\bimpulse responses?\b": "recording", r"Helmholtz": "bottle", r"\bka\b|\bBP\b": None, r"\bmu=|sigma|\bxi=|GEV": None,
        r"\bUCS\b": None, r"\bFm\.": None, r"\bum\b": None, r"\bRMSE\b": None, r"\bR2\b": None, r"\bsd\b": None, r"[Oo]dds ratio|dimension 2|p ?< ?0|[Ss]ignificant \(": None, r"\bcents\b": "semitone", r"[Hh]igh-Q|\bno Q\b": None, r"orthostat": "upright",
        r"stylolite": "seam", r"\bmicritic|\bmicrite": "fine", r"\bsurface recession|\brecession\b": None, r"geopolymer": None, r"\bSchroeder": None, r"\bOGL\b": None, r"semi-quantitative": None, r"\bmodal\b|\broom modes?\b": None}
FINE = {r"geopolymer"}


@pytest.mark.parametrize("word", [w for w in HARD if w not in FINE])
def test_hard_words_are_explained_in_place_or_not_used(word):
    explained = HARD[word]
    found = [(w, t) for w, t in SHOWN if not re.search(r"/title$|/name$|/alias|/instrument$|sources\b|/size$|/what$|/decay/list", w) and re.search(word, t) and not (explained and explained in t.lower())]
    assert not found, found[:5]


def test_the_three_timings_at_kanheri_are_explained_beside_them():
    for part in next(p for p in FILES["sound"]["places"] if p["name"] == "Kanheri Caves")["parts"]:
        for r in part["results"]:
            assert [k for k, _ in r["decay"]["list"]] == ["T10", "T20", "T30"] and "three ways to time the same dying sound" in r["note"]


def test_a_reworded_text_that_left_the_data_stops_the_build():
    import sys
    sys.path.insert(0, str(PHYSICAL.parents[1] / "scripts"))
    import physical_words

    used: set = set()
    assert physical_words.plain({"note": "NULL RESULT, kept on purpose. Authors suggest gaps in the walls and a permeable mound as reasons.", "id": "Brazilian", "cond": "Brazilian", "search": "How it was looked for: one search."}, used) == {
        "note": "Tested, and the note wasn't there. The authors suggest gaps in the walls and a mound that lets air through as reasons.", "id": "Brazilian", "cond": "splitting test"}
    assert "Brazilian" not in physical_words.unused(used) and "As Luxor." in physical_words.unused(used)


# ---------------------------------------------------------------- who says it
REASONS = [(p["name"], d["id"], w) for p in FILES["sound"]["places"] for d in p.get("differences", []) for w in d["why"]]


def by(did, name):
    found = [w for _, d, w in REASONS if d == did and name in (w.get("by") or "")]
    assert found, (did, name)
    return found[0]


def test_every_idea_is_credited_or_owned_by_the_app():
    for place, did, w in REASONS:
        assert w.get("by"), (place, did, w["text"])  # a blank would hide that nobody was looked up
        if "app" in re.findall(r"\w+", w["by"]):
            assert w["by"] == "app", (did, w["by"])  # the page turns exactly this word into "This app's own reasoning"


def test_an_alternative_idea_of_the_apps_own_says_that_no_author_was_found():
    own = [(did, w["text"]) for _, did, w in REASONS if w["side"] == "alternative" and w["by"] == "app"]
    assert {did for did, _ in own} <= {"d6"}, own
    assert all(w.get("looked") for _, did, w in REASONS if w["side"] == "alternative" and w["by"] == "app")
    assert not any(w.get("looked") for _, _, w in REASONS if w["by"] != "app")


def test_the_apps_own_part_in_a_figure_is_said():
    for where, text in SHOWN:
        if re.search(r"\bapp\b", text) and text != "app":
            assert re.search(r"this app\b|this app's", text, re.I), (where, text)


@pytest.mark.parametrize("did, name, says, never, side, link", [
    ("d7", "Jean-Pierre Houdin", ["second entrance", "north wall", "two antechambers", "1986", "north-west corner", "nw9"], ["shafts or other rooms"], "alternative", "34_clues_for_the_theory.pdf"),
    ("precision-1", "Ben van Kerkwyk (UnchartedX)", ["heirlooms", "earlier", "technologically advanced"], [], "alternative", "veronicasart.com"),
    ("sound-15", "Vitruvius", ["voice", "mathematicians", "musicians", "theatres in general", "epidaurus"], ["copied"], "alternative", "cts.perseids.org"),
    ("sound-9", "Debertolis", ["faults", "hollow", "no underground streams"], [], "alternative", "Debertolis"),
    ("petra_aspect", "Paradise", ["and also in wetting and drying"], ["even more"], "physical", "10.5026/jgeography.126.455"),
    ("d1", "ELGabry", ["actively", "earthquake", "don't say the rooms were built"], [], "mainstream", "PMC13194686"),
    ("d2", "summary", ["builders", "earthquakes", "can't be shown"], [], "alternative", "PMC13194686"),
    ("d3", "Christopher Dunn", ["harmony", "earth", "quartz", "electricity", "grand gallery", "resonators"], [], "alternative", "dunn-giza-power-plant"),
    ("sound-4", "Newgrange page", ["2 hz", "body", "states of mind"], [], "alternative", "aaronwatson.co.uk/newgrange"),
    ("materials-1", "Lozano", ["first roof slab", "damp"], [], "mainstream", "PMC10692229"),
    ("sound-12", "Oommen Thomas", ["ribs", "on purpose", "surmise"], [], "alternative", "az-cf-226237"),
])
def test_ideas_with_a_published_author_name_him(did, name, says, never, side, link):
    w = by(did, name)
    text = w["text"].lower()
    assert all(s in text for s in says) and not any(n in text for n in never), text
    assert w["side"] == side and link in w["source"]["url"]


def test_the_apps_water_idea_at_gobekli_tepe_gives_the_papers_own_answer():
    water = next(w["text"] for _, did, w in REASONS if did == "sound-9" and w["text"].startswith("Water"))
    assert "no underground streams are known" in water


def test_nothing_is_said_of_the_builders_intent_at_stonehenge():
    assert "intent" not in by("sound-10", "Rupert Till")["tested"]


# ---------------------------------------------------------------- the right page, and figures in words
def test_the_valley_temple_s_halls_are_not_the_sphinx_s():
    place = {p["name"]: p for p in FILES["sound"]["places"]}
    assert not any("hall" in u or "Side rooms" in u for u in place["Great Sphinx of Giza"]["untested"])
    assert {"Valley Temple: T-shaped granite hall", "Valley Temple: side rooms"} <= set(place["Pyramid of Khafre, Giza"]["untested"])


def test_the_painted_caves_say_the_link_in_words():
    caves = [d for p in FILES["sound"]["places"] for d in p.get("differences", []) if d["id"] == "sound-11"]
    assert len(caves) == 5
    for d in caves:
        assert "0.462" not in json.dumps(d) and "2.2 times" in d["cells"][0]["text"] and "18%" in d["size"] and "chance" in d["size"]
