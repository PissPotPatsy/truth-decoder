"""The app's own plans and sections, drawn from published dimensions, for the difference maps. Used by build_physical.py.

Nothing here is traced from anyone's artwork. Each map says where its shapes come from and which positions are only
approximate. A map is {id, place, title, view, note, dims, views, back, parts, layers}:
  parts   {id, label, about, shape, approx?}; shape is {"poly": [[x, y], ...]} or {"line": [[x, y], ...], "w": width}
  layers  {id, label, unit, kind, note, error?, values: {part id: {lo, hi, text?, n?}}}; a part with no value is untested
y runs downwards, as on a screen, so heights are negative."""
from __future__ import annotations

import math

IN = 0.0254
PETRIE = {"title": "Petrie 1883, The Pyramids and Temples of Gizeh, sections 25 and 64 (public domain)", "url": "https://www.rombergintegrali.org/gizapiramitleri/Pyramids_and_Temples_of_Gizeh/c7.html"}
VIBRATION = {"title": "ELGabry and others 2026, Scientific Reports 16, 14032, Table 1 (CC BY 4.0)", "url": "https://doi.org/10.1038/s41598-026-49962-6"}
ULTRASOUND = {"title": "Maier and others 2026, Scientific Reports (CC BY 4.0)", "url": "https://doi.org/10.1038/s41598-026-54151-6"}
WOLFE = {"title": "Wolfe, Swanson and Till 2020, Table 1", "url": "https://arxiv.org/abs/2010.13697"}


def rnd(points):
    return [[round(x, 2), round(y, 2)] for x, y in points]


def box(x0, x1, low, high):
    return {"poly": rnd([(x0, -low), (x1, -low), (x1, -high), (x0, -high)])}


def poly(*pts):
    return {"poly": rnd([(x, -y) for x, y in pts])}


def line(*pts, w=1.2):
    return {"line": rnd([(x, -y) for x, y in pts]), "w": w}


def span(xs, **more):
    return {"lo": min(xs), "hi": max(xs), **more}


RANK, BASIS = ("ok", "corrected", "unconfirmed"), ("read", "abstract", "secondhand")


def checked(*rs) -> dict:
    """The least certain standing of the results a figure rests on."""
    return {"check": max((r.get("check", "unconfirmed") for r in rs), key=RANK.index), "basis": max((r.get("basis", "read") for r in rs), key=BASIS.index)}


def doubt(r: dict) -> str:
    return (", quoted" if r.get("basis") == "secondhand" else "") + (", not re-checked" if r.get("check", "unconfirmed") == "unconfirmed" else "")


def khufu(rows: dict) -> dict:
    """South on the right. x is metres from the pyramid's north edge, y metres above its pavement, both from Petrie."""
    p = lambda a, b: (a * IN, b * IN)  # noqa: E731
    base, top = 9068.8 * IN, 5776.0 * IN
    face = lambda y: y * (base / 2) / top  # noqa: E731  where the north face is at height y
    top_asc, step, queen_n, king_n = p(2907.3, 852.6), p(4534.5, 1694.1), p(4402.1, 834.4), p(4865.0, 1692.8)
    sub, (dead_n, dead_y), (dead_s, dead_y2) = p(4737, -1056), p(4900, -1219), p(5546, -1213)
    king_s, king_top, queen_s = king_n[0] + 206.13 * IN, 1922.6 * IN, queen_n[0] + 205.85 * IN
    gallery = 8.6
    parts = [
        ("ground", "Ground in front of the pyramid", {**line((-16, 0), (-3, 0), w=2.4)}, True),
        ("outer", "Outer stones of the north face", line((face(20) - 0.6, 20), (face(34) - 0.6, 34), w=2.2), True),
        ("mamun-outside", "Outer stones by al-Ma'mun's entrance", line((face(5) - 0.8, 5), (face(9) - 0.8, 9), w=2.2), True),
        ("mamun", "Al-Ma'mun's passage", line((face(7) + 1, 7), (36, 6.4)), True),
        ("descending", "Descending passage", line(p(524.1, 668.2), p(4228, -1181)), False),
        ("small-passage", "Passage to the Subterranean Chamber", line(p(4228, -1181), p(4574, -1178)), False),
        ("subterranean", "Subterranean Chamber", box(sub[0] - 4.14, sub[0] + 4.14, sub[1] - 3.18, sub[1]), False),
        ("dead-end", "Dead-end passage", line((dead_n, dead_y + 0.4), (dead_s, dead_y2 + 0.4), w=0.9), False),
        ("ascending", "Ascending passage", line(p(1517.8, 179.9), top_asc), False),
        ("gallery", "Grand Gallery", poly(top_asc, step, (step[0], step[1] + gallery), (top_asc[0], top_asc[1] + gallery)), False),
        ("queen-passage", "Passage to the Queen's Chamber", line((top_asc[0], queen_n[1] + 0.6), (queen_n[0], queen_n[1] + 0.6)), False),
        ("queen", "Queen's Chamber", poly(queen_n, (queen_s, queen_n[1]), (queen_s, queen_n[1] + 4.69), ((queen_n[0] + queen_s) / 2, queen_n[1] + 6.23), (queen_n[0], queen_n[1] + 4.69)), False),
        ("king-passage", "Passage to the King's Chamber", line((step[0], step[1] + 0.55), (king_n[0], king_n[1] + 0.55)), False),
        ("antechamber", "Antechamber with its granite slab", box(4647.8 * IN, 4763.9 * IN, 1692.6 * IN + 1.2, 1841.5 * IN), False),
        ("king", "King's Chamber", box(king_n[0], king_s, king_n[1], king_top), False),
        ("relieving-tunnel", "Tunnel into the relieving chambers", line((step[0], 50.6), (king_n[0], 50.6), w=0.9), True),
        *[(f"relieving-{i}", f"Relieving chamber {i}" + (" (Davison's)" if i == 1 else ""), box(king_n[0], king_s, 48.86 + 3.05 * (i - 1) + 0.9, 48.86 + 3.05 * i - 0.3), True) for i in range(1, 5)],
        ("relieving-5", "Relieving chamber 5 (Campbell's)", poly((king_n[0], 62), (king_s, 62), (king_s, 63.4), ((king_n[0] + king_s) / 2, 65), (king_n[0], 63.4)), True),
    ]
    mid = king_n[1] + 1.2
    shaft = lambda x0, y0, deg, way, length: line((x0, y0), (x0 + way * length * math.cos(math.radians(deg)), y0 + length * math.sin(math.radians(deg))), w=0.45)  # noqa: E731
    # The shafts come first, so the rooms are drawn over them.
    parts = [("king-shafts", "King's Chamber shafts", {"lines": [shaft(king_n[0], mid, 32.6, -1, 72)["line"], shaft(king_s, mid, 45, 1, 52)["line"]], "w": 0.45}, True),
              ("queen-shafts", "Queen's Chamber shafts", {"lines": [shaft(queen_n[0], queen_n[1] + 1.6, 39.1, -1, 62)["line"], shaft(queen_s, queen_n[1] + 1.6, 39.6, 1, 60)["line"]], "w": 0.45}, True), *parts]
    measured = {"ground": "Ground in front of the pyramid", "outer": "Outer stones", "mamun-outside": "Outer stones in front of al-Ma'mun's passage", "mamun": "al-Ma'mun's passage",
                "descending": "Descending passage, entrance", "small-passage": "Small passage joined to the Subterranean Chamber", "subterranean": "Subterranean Chamber",
                "queen-passage": "Passage to the Queen's Chamber (15 m from its start)", "queen": "Queen's Chamber", "king-passage": "King's Chamber entrance passage", "king": "King's Chamber",
                "relieving-tunnel": "Tunnel into the relieving chambers", "relieving-1": "Relieving chamber 1 (lowest, Davison)",
                **{f"relieving-{i}": f"Relieving chamber {i}" for i in range(2, 5)}}
    shake = {k: next(r for r in rows[v] if r["of"] == "structure_vibration" and r["kind"] == "measured") for k, v in measured.items()}
    air = lambda part, kind: [r for r in rows.get(part, []) if r["of"] == "air_sound" and r["kind"] == kind and r.get("hz")]  # noqa: E731
    calc = {"king": "King's Chamber", "queen": "Queen's Chamber", "subterranean": "Subterranean Chamber", "gallery": "Grand Gallery", "antechamber": "Antechamber with granite leaf and portcullis slots",
            "descending": "Descending passage", "ascending": "Ascending passage", "queen-passage": "Horizontal passage to the Queen's Chamber", "dead-end": "Dead-end passage south of the Subterranean Chamber",
            "relieving-1": "Relieving chamber 1 (lowest, Davison)", "relieving-5": "Relieving chamber 5 (top, Campbell)", **{f"relieving-{i}": f"Relieving chamber {i}" for i in range(2, 5)}}
    lowest = {}
    for k, v in calc.items():
        own = [min(r["hz"]) for r in air(v, "calculated") if r.get("by_app")]
        if own:
            lowest[k] = span(own)
    heard = {}
    for k in ("king", "queen", "subterranean", "dead-end"):
        rs = air(calc[k], "measured")
        tones = sorted({h for r in rs for h in r["hz"]})
        heard[k] = {"lo": tones[0], "hi": tones[0], "text": "; ".join(f"{', '.join(f'{h:g}' for h in r['hz'])} Hz ({r['who'].split(',')[-1].strip() if 'Collins' in r['who'] else r['who'].split('(')[0].split(',')[0].strip()}{doubt(r)})" for r in rs), "tests": len(rs), **checked(*rs)}
    return {"id": "khufu-section", "place": "great-pyramid-of-khufu", "title": "The Great Pyramid, cut from north to south", "view": "section",
            "note": "Drawn by this app from Petrie's measurements. Passages are drawn thicker than life so they can be seen. Dashed parts are placed roughly: their spots aren't given in numbers.",
            "dims": [PETRIE, {"title": "Shaft angles from Gantenbrink's 1993 survey"}],
            "views": [{"id": "rooms", "label": "The rooms", "box": [66, -70, 80, 56]}, {"id": "whole", "label": "The whole pyramid", "box": [-20, -152, 272, 188]}],
            "scale_m": {"rooms": 10, "whole": 50}, "ends": ["North", "South"],
            "back": [poly((0, 0), (base / 2, top), (base, 0)), line((-20, 0), (base + 20, 0), w=0.3)],
            "parts": [{"id": i, "label": n, "shape": s, **({"approx": True} if a else {})} for i, n, s, a in parts],
            "layers": [
                {"id": "shake-strength", "label": "How strongly the stone shakes", "unit": "", "what": "times", "kind": "measured", "difference": "d1", "sources": [VIBRATION],
                 "values": {k: span(r["height"], n=r["points"], **checked(r)) for k, r in shake.items()},
                 "note": "Everyday ground shaking, picked up at 37 points. The figure compares sideways with up-and-down shaking; it has no unit. This is stone moving, not sound in the air.",
                 "error": "The paper gives no error. Points were measured one after another, not together."},
                {"id": "shake-hz", "label": "What note the stone shakes at", "unit": "Hz", "kind": "measured", "difference": "d2", "sources": [VIBRATION],
                 "values": {k: span(r["hz"], n=r["points"], **checked(r)) for k, r in shake.items()}, "smallest": 0.3,
                 "note": "The same 37 points. All of it is far below hearing.",
                 "error": "The figures were smoothed over 0.25 Hz, so gaps under about 0.3 Hz between rooms mean little."},
                {"id": "heard", "label": "Lowest strong tone found in the air", "unit": "Hz", "kind": "measured", "difference": "d3", "mixed": True, "sources": [{"title": "Danley 2000; Collins and Hale 2019; Reid 1996; Audio Ease 2011: see the list below"}],
                 "values": heard, "note": "Different teams, different methods: a loudspeaker sweep, phones left recording, a singing voice. A gap between rooms may be the method, not the place.",
                 "error": "No team gives an error. Phones pick up little below 20 Hz."},
                {"id": "calculated", "label": "Deepest note a room's size allows", "unit": "Hz", "kind": "calculated", "sources": [PETRIE],
                 "values": lowest, "note": "This app's own sums from each room's size, as if it were a plain closed box or tube. Real rooms with doors and rough roofs differ by a few percent. Never mixed with the measured layers."},
            ]}


def king_walls(rows: dict) -> dict:
    walls = [("North wall", 10.475), ("East wall", 5.236), ("South wall", 10.475), ("West wall", 5.236)]
    parts, values, x, h = [], {}, 0.0, 5.838 / 5
    for name, w in walls:
        for i in range(5):
            pid = f"{name.split()[0].lower()}-{i + 1}"
            row = ("lower row", "upper row")[i] if i < 2 else None
            parts.append({"id": pid, "label": f"{name}, " + (row or f"row {i + 1} from the floor"), "shape": box(x, x + w, i * h, (i + 1) * h)})
            if row:
                r = next(r for r in rows[f"King's Chamber wall: {name}, {row}"] if r.get("speed"))
                values[pid] = {"lo": r["speed"]["mean"], "hi": r["speed"]["mean"], "text": f"{r['speed']['mean']} m/s, give or take {r['speed']['sd']}", "n": r["speed"]["blocks"], **checked(r)}
        x += w + 1.4
    return {"id": "king-walls", "place": "great-pyramid-of-khufu", "title": "The King's Chamber walls, folded flat", "view": "walls",
            "note": "Drawn by this app from Petrie's measurements: four walls, five rows of granite, seen from inside. Single blocks aren't drawn.", "dims": [PETRIE],
            "views": [{"id": "all", "label": "All four walls", "box": [-0.8, -7.4, x + 0.2, 10.4]}], "scale_m": {"all": 5}, "back": [],
            "captions": [{"text": n, "x": sum(w + 1.4 for _, w in walls[:i]) + walls[i][1] / 2, "y": -6.2} for i, (n, _) in enumerate(walls)], "parts": parts,
            "layers": [{"id": "speed", "label": "How fast sound waves cross the granite", "unit": "m/s", "kind": "measured", "difference": "d6", "sources": [ULTRASOUND], "values": values, "smallest": 90,
                        "note": "Slower waves can mean more fine cracks, damp or a different block of granite. The two lowest rows were tested in 2022; the rows above weren't.",
                        "error": "Blocks differ by about 90 m/s anyway. The slowest and fastest rows differ by 119 m/s, too little to call a pattern, so every tested row gets one colour."}]}


def hypogeum(rows: dict, chambers: list[dict]) -> dict:
    spots = {"18": (0, 0), "20": (8, 0), "24": (14, 0), "25": (0, 6.2), "26": (4, 6.2), "27": (8.8, 6.2)}
    size = {c["part"].split()[-1]: c["dimensions_m"] for c in chambers if "Saflieni" in c["site"]}
    parts, peaks, low, off = [], {}, {}, {}
    for n, (x, y) in spots.items():
        d, r = size[n], next(r for r in rows[f"Chamber {n}"] if r.get("hz"))
        pid = f"chamber-{n}"
        parts.append({"id": pid, "label": f"Chamber {n}", "short": n, "shape": {"poly": rnd([(x, y), (x + d["x"], y), (x + d["x"], y + d["y"]), (x, y + d["y"])])}})
        peaks[pid] = r["hz"]
        low[pid] = {"lo": r["hz"][0], "hi": r["hz"][0], "text": f"{r['hz'][0]:g} Hz; all: {', '.join(f'{h:g}' for h in r['hz'])}"}
        c = 343.0
        box_notes = [c / 2 * math.sqrt(sum((k / s) ** 2 for k, s in zip(m, (d["x"], d["y"], d["z"])) if s)) for m in [(a, b, e) for a in range(4) for b in range(4) for e in range(3 if d["z"] else 1) if a + b + e]]
        gaps = [h - min(box_notes, key=lambda f: abs(f - h)) for h in r["hz"]]  # noqa: B023
        worst = max(gaps, key=abs)
        off[pid] = {"lo": round(worst, 1), "hi": round(worst, 1), "text": f"{worst:+.1f} Hz at the note that fits worst, of {len(gaps)}"}
    parts += [{"id": "oracle", "label": "Oracle Room", "approx": True, "shape": {"poly": [[13.6, 6.2], [18, 6.2], [18, 9.4], [13.6, 9.4]]}},
              {"id": "main", "label": "Main Chamber", "approx": True, "shape": {"poly": [[0, 12], [4.4, 12], [4.4, 14.4], [0, 14.4]]}}, {"id": "holy", "label": "Holy of Holies", "approx": True, "shape": {"poly": [[5.2, 12], [9.6, 12], [9.6, 14.4], [5.2, 14.4]]}},
              {"id": "upper", "label": "Upper level", "approx": True, "shape": {"poly": [[10.4, 12], [13.8, 12], [13.8, 14.4], [10.4, 14.4]]}}, {"id": "lower", "label": "Lower level", "approx": True, "shape": {"poly": [[14.6, 12], [18, 12], [18, 14.4], [14.6, 14.4]]}}]
    till = next(r for r in rows["Oracle Room (Oracle Chamber)"] if r.get("decay"))
    deb = next(r for r in rows["Oracle Room"] if r.get("hz"))
    mean = next(r for part, rs in rows.items() if part.startswith("Mean of the six") for r in rs)
    band = dict(zip(till["decay"]["hz"], till["decay"]["rows"]["T20"]))
    fitted = "The notes themselves were measured, as one average over these six rooms. Which room each belongs to was then worked out from the rooms' sizes, so the colours here are calculated, not measured."
    return {"id": "hypogeum-rooms", "place": "hal-saflieni-hypogeum", "title": "The Hypogeum's rooms, and the notes that fit them", "view": "rooms side by side",
            "note": "Not a map of the site: numbered rooms are drawn to size from published lengths, then set side by side. Dashed boxes have no published size here. The studies don't say which number the Oracle Room has, if any.",
            "dims": [WOLFE], "views": [{"id": "all", "label": "All rooms", "box": [-0.8, -1.2, 20, 18.6]}], "scale_m": {"all": 5}, "back": [], "parts": parts,
            "measured": {"label": "Measured: the average over the six rooms", "hz": mean["hz"], "sources": [WOLFE]},
            "layers": [
                {"id": "shared", "label": "Rooms a note fits", "unit": "Hz", "kind": "calculated", "difference": "sound-1", "sources": [WOLFE], "peaks": peaks, "values": {}, "note": fitted,
                 "error": "Each measured note is about 1 Hz wide. The authors count anything within 3 Hz as a fit."},
                {"id": "lowest", "label": "Lowest note that fits", "unit": "Hz", "kind": "calculated", "difference": "sound-1", "sources": [WOLFE], "values": low, "note": fitted, "error": "The authors count anything within 3 Hz as a fit."},
                {"id": "off", "label": "Measured notes minus calculated ones", "unit": "Hz", "kind": "difference", "sources": [WOLFE], "values": off, "smallest": 3,
                 "note": "Each measured note against the nearest note a plain box of the room's size would have; sums by this app. The note that fits worst is shown.",
                 "error": "The authors count anything within 3 Hz as a match. With this many possible notes, a near match often comes by chance."},
                {"id": "oracle", "label": "Tested on its own: strong notes", "unit": "Hz", "kind": "measured", "difference": "sound-2", "sources": [{"title": "Debertolis, Coimbra and Eneix 2015", "url": deb["source"]["url"]}],
                 "values": {"oracle": {"lo": 68, "hi": 70, "text": "68 to 70 Hz, and 114 Hz", **checked(deb)}}, "note": "Only the Oracle Room has been tested by itself in a study that could be read. The team used voices, a conch, a horn and drums.",
                 "error": "No error given. A voice or drum only wakes notes it contains."},
                {"id": "echo", "label": "Tested on its own: how long a low note rings", "unit": "s", "kind": "measured", "difference": "sound-3", "sources": [{"title": "Till 2017, Antiquity, supplement, Table S8", "url": till["source"]["url"]}],
                 "values": {"oracle": {"lo": band[125], "hi": band[125], "text": f"{band[125]:g} s at 125 Hz; {band[63]:g} s at 63 Hz; {band[1000]:g} s at 1,000 Hz", "n": 1, **checked(till)}},
                 "note": "Only the Oracle Room has a published figure that could be read: one loudspeaker spot, one microphone spot.", "error": "No error given."},
            ]}


def sphinx(diffs: dict) -> dict:
    P = lambda *pts: {"poly": rnd(pts)}  # noqa: E731
    floor = {c["part"]: c for c in diffs["sphinx_floor_seismic"]["cells"]}
    west, sides, front = floor["west/rear S3"], floor["north and south sides S1, S2"], floor["front S4"]
    words = {c["part"]: {"text": c["text"], **checked(c)} for c in diffs["sphinx_walls_west_vs_east"]["cells"]}
    return {"id": "sphinx-plan", "place": "great-sphinx-of-giza", "title": "The Sphinx enclosure from above", "view": "plan, not to scale",
            "note": "A plain sketch by this app to show which side is which. It isn't to scale. The Sphinx faces east.", "dims": [], "ends": ["West", "East"],
            "views": [{"id": "all", "label": "The enclosure", "box": [-3, -7, 106, 70]}], "back": [],
            "outline": [P((20, 24), (70, 22), (74, 25), (92, 25), (92, 29), (78, 29), (78, 32), (92, 32), (92, 36), (74, 36), (70, 39), (20, 37), (16, 30.5))],
            "parts": [{"id": "wall-west", "label": "West wall", "shape": P((0, 0), (5, 0), (5, 60), (0, 60))}, {"id": "wall-sw", "label": "South wall, west part", "shape": P((6, 55), (50, 55), (50, 60), (6, 60))},
                      {"id": "wall-se", "label": "South wall, east end", "shape": P((51, 55), (100, 55), (100, 60), (51, 60))},
                      {"id": "floor-west", "label": "Floor behind the rump (line S3)", "shape": P((6, 1), (15, 1), (15, 54), (6, 54))}, {"id": "floor-north", "label": "Floor on the north side", "shape": P((16, 1), (80, 1), (80, 20), (16, 20))},
                      {"id": "floor-south", "label": "Floor on the south side", "shape": P((16, 41), (80, 41), (80, 54), (16, 54))}, {"id": "floor-east", "label": "Floor in front (line S4)", "shape": P((94, 1), (100, 1), (100, 54), (94, 54))}],
            "layers": [
                {"id": "floor", "label": "Depth of weathered rock under the floor", "unit": "m", "kind": "measured", "difference": "sphinx_floor_seismic", "sources": diffs["sphinx_floor_seismic"]["sources"],
                 "values": {"floor-west": {"lo": west["lo"], "hi": west["hi"], "n": 1, **checked(west)}, "floor-north": {"lo": sides["lo"], "hi": sides["hi"], "n": 1, **checked(sides)}, "floor-south": {"lo": sides["lo"], "hi": sides["hi"], "n": 1, **checked(sides)},
                            "floor-east": {"lo": front["lo"], "hi": front["hi"], "text": "1.8 to 2.5 m; the joint paper has nearly 4 m", "n": 1, **checked(front)}},
                 "note": "From sound waves sent through the ground in 1991 by Dobecki and Schoch. One line of instruments on each side. A fifth line, S9, gave 1.2 to 1.5 m; its place wasn't given in the pages read.",
                 "error": "No error is given in the pages read. The depths were read in later articles that quote the paper."},
                {"id": "walls", "label": "Wear on the walls, in words", "unit": "", "kind": "words", "levels": [[0, "Little or none of this wear"], [2, "Deep and rounded"]], "difference": "sphinx_walls_west_vs_east", "sources": diffs["sphinx_walls_west_vs_east"]["sources"],
                 "values": {"wall-west": {"level": 2, **words["west wall"]}, "wall-sw": {"level": 2, **words["south wall, west part"]}, "wall-se": {"level": 0, **words["south wall, east end"]}},
                 "note": "Colin Reader's description. Nobody has published the wear in millimetres, wall by wall. That is the missing measurement."}]}


def petra(diffs: dict) -> dict:
    P = lambda *pts: {"poly": rnd(pts)}  # noqa: E731
    v = {c["part"].replace("faces looking ", ""): c for c in diffs["petra_aspect"]["cells"]}
    shapes = {"north": P((0, 0), (20, 0), (15, 5), (5, 5)), "east": P((20, 0), (20, 20), (15, 15), (15, 5)), "south": P((20, 20), (0, 20), (5, 15), (15, 15)), "west": P((0, 20), (0, 0), (5, 5), (5, 15))}
    return {"id": "petra-faces", "place": "petra", "title": "Petra's quarry faces, by the way they look", "view": "compass, not to scale", "note": "A compass sketch by this app: each side stands for the rock faces that look that way.",
            "dims": [], "views": [{"id": "all", "label": "Four directions", "box": [-6, -4, 32, 28]}], "back": [], "captions": [{"text": "N", "x": 10, "y": -1.2}, {"text": "S", "x": 10, "y": 22.4}, {"text": "W", "x": -2, "y": 10.6}, {"text": "E", "x": 22, "y": 10.6}],
            "parts": [{"id": k, "label": f"Faces looking {k}", "shape": s} for k, s in shapes.items()],
            "layers": [{"id": "wear", "label": "Stone lost in 1,000 years", "unit": "mm", "kind": "measured", "difference": "petra_aspect", "sources": [{"title": "Paradise 2002, quoted in Waragai 2017", "url": "https://doi.org/10.5026/jgeography.126.455"}],
                        "values": {k: {"lo": c["lo"], "hi": c["hi"], **checked(c)} for k, c in v.items()}, "note": "Dressed quarry faces about 2,000 years old.", "error": "Ranges, not errors: east and north don't overlap."}]}


def draw(sound: dict, chambers: list[dict]) -> list[dict]:
    place = {p["id"]: p for p in sound["places"]}
    rows = lambda pid: {x["part"]: x["results"] for x in place[pid]["parts"]}  # noqa: E731
    diffs = {d["id"]: d for p in sound["places"] for d in p.get("differences", [])}
    return [khufu(rows("great-pyramid-of-khufu")), king_walls(rows("great-pyramid-of-khufu")), hypogeum(rows("hal-saflieni-hypogeum"), chambers), sphinx(diffs), petra(diffs)]
