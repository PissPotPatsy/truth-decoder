"""Build frontend/world.js, the land outline behind the Sites map, from Natural Earth's 1:110m land polygons
(public domain, https://www.naturalearthdata.com). Simplified and rounded to 0.1 degree to stay small.

  python tools/build_world_outline.py ne_110m_land.geojson
"""
import json
import sys
from pathlib import Path


def simplify(pts, tol):
    """Douglas-Peucker on a ring of [lon, lat] points."""
    if len(pts) < 4:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        (x1, y1), (x2, y2) = pts[a], pts[b]
        dx, dy = x2 - x1, y2 - y1
        n = (dx * dx + dy * dy) ** 0.5 or 1e-12
        best, idx = -1.0, None
        for i in range(a + 1, b):
            x0, y0 = pts[i]
            d = abs(dy * x0 - dx * y0 + x2 * y1 - y2 * x1) / n
            if d > best:
                best, idx = d, i
        if idx is not None and best > tol:
            keep[idx] = True
            stack += [(a, idx), (idx, b)]
    return [p for p, k in zip(pts, keep) if k]


def main(src):
    data = json.loads(Path(src).read_text(encoding="utf-8"))
    rings = []
    for f in data["features"]:
        g = f["geometry"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        for poly in polys:
            pts = poly[0]
            # A closed ring has the same first and last point; split it at the far side so both halves simplify.
            far = max(range(len(pts)), key=lambda i: (pts[i][0] - pts[0][0]) ** 2 + (pts[i][1] - pts[0][1]) ** 2)
            ring = simplify(pts[:far + 1], 0.15)[:-1] + simplify(pts[far:], 0.15)
            if len(ring) >= 4:
                flat = []
                for lon, lat in ring:
                    flat += [round(lon * 10), round(lat * 10)]
                rings.append(flat)
    out = Path(__file__).resolve().parents[1] / "frontend" / "world.js"
    body = json.dumps(rings, separators=(",", ":"))
    out.write_text("/* Land outline for the Sites map: Natural Earth 1:110m land (public domain), simplified.\n"
                   "   Rings of [lon*10, lat*10, ...]. Rebuild with tools/build_world_outline.py. */\n"
                   f"window.TD_WORLD = {body};\n", encoding="utf-8")
    print(out, len(rings), "rings", out.stat().st_size, "bytes")


if __name__ == "__main__":
    main(sys.argv[1])
