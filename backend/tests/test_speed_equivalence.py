"""The fast routes give the same answers as the plain ones they replaced."""
import numpy as np
from sqlalchemy import event

from app import sky, starcat
from app.models import Verdict
from app.rivals import latest_verdict, latest_verdicts


def test_star_positions_follow_erfa_pmsafe():
    for cat in starcat.CATALOGUES:
        a = starcat.arrays(cat)
        idx = np.arange(a["n"])
        for year in (-999_999, -120_000, -2559, 0, 1991.25, 2000, 4000):
            fast = starcat.positions(cat, year)
            vec, then, now = starcat._pmsafe(a, idx, np.full(len(idx), float(year)))
            assert np.allclose(fast["vec"], vec, rtol=0, atol=1e-13)
            assert np.allclose(fast["distance_ratio"], now / then, rtol=1e-12)
    some = np.array([5, 2, 9])
    assert np.array_equal(starcat.positions("full", -5000, some)["vec"], starcat.positions("full", -5000)["vec"][some])


def test_constellations_take_the_first_boundary_that_holds_the_point():
    (lo, hi, dec_lo, abbrs), names = sky._boundaries()
    rng = np.random.default_rng(1)
    ra, dec = rng.uniform(0, 360, 400), np.degrees(np.arcsin(rng.uniform(-1, 1, 400)))
    together = sky._constellations(ra, dec, -2559)
    assert together == [sky._constellations([r], [d], -2559)[0] for r, d in zip(ra, dec)]
    assert sky._constellations([0.0], [-90.0], 1875)[0] == names["Oct"]


def test_latest_verdicts_match_one_at_a_time_and_take_one_query(session):
    session.add(Verdict(claim_id="CLM-SPHINX-001", version=1, status="graded", grade="speculative", judged_by="test"))
    session.commit()
    seen = []
    event.listen(session.get_bind(), "before_cursor_execute", lambda *a: seen.append(a[2]))
    every = latest_verdicts(session)
    assert len(seen) == 1 and every["CLM-SPHINX-001"].version == 1
    assert all(latest_verdict(session, cid) is v for cid, v in every.items())
