"""Sky engine from the command line.

  python -m scripts.sky sky --site giza --year -2559            whole-sky report (year -2559 is 2560 BC)
  python -m scripts.sky sky --site giza --year -499999          deep time: 500,000 BC, every star brighter than magnitude 5 then
  python -m scripts.sky when --star Alnitak --lat 29.9792 --altitude 45 --side south
  python -m scripts.sky when --star Sirius --site giza --azimuth 114
  python -m scripts.sky matches --site giza --year -2559 --altitude 45 --side south --tolerance 1
  python -m scripts.sky check spec.json                         alignment check, same format as an anomaly's checks

Add --json to any command for machine-readable output (for agents and n8n).
"""
import argparse
import json
import sys

from app import sky


def _lat(args):
    if args.site:
        if args.site not in sky.SITES:
            sys.exit(f"Unknown site. Choose from: {', '.join(sky.SITES)}")
        return sky.SITES[args.site]["lat"]
    if args.lat is None:
        sys.exit("Give --site or --lat.")
    return args.lat


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("sky", "when", "matches"):
        p = sub.add_parser(name)
        p.add_argument("--site")
        p.add_argument("--lat", type=float)
        p.add_argument("--horizon", type=float, default=0.0, help="Apparent horizon altitude in degrees")
        p.add_argument("--json", action="store_true")
        p.add_argument("--catalogue", choices=["classic", "full"], help="classic: 35 bright stars; full: every star brighter than magnitude 5 then")
        if name in ("sky", "matches"):
            p.add_argument("--year", type=float, required=True, help="Astronomical year: -2559 is 2560 BC")
        if name in ("when", "matches"):
            p.add_argument("--altitude", type=float, help="Meridian altitude to match")
            p.add_argument("--azimuth", type=float, help="Rising azimuth to match")
            p.add_argument("--side", default="auto", choices=["auto", "north", "south"])
        if name == "when":
            p.add_argument("--star", required=True)
            p.add_argument("--from-year", type=float, default=-13000)
            p.add_argument("--to-year", type=float, default=2000)
        if name == "matches":
            p.add_argument("--tolerance", type=float, default=1.0)
    c = sub.add_parser("check")
    c.add_argument("spec")
    c.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    try:
        if args.cmd == "check":
            out = sky.alignment_check(json.loads(open(args.spec, encoding="utf-8").read()))
        elif args.cmd == "sky":
            out = sky.compute(_lat(args), args.year, args.horizon, catalogue=args.catalogue)
        else:
            if (args.altitude is None) == (args.azimuth is None):
                sys.exit("Give exactly one of --altitude or --azimuth.")
            quantity = "meridian_altitude" if args.altitude is not None else "rising_azimuth"
            value = args.altitude if args.altitude is not None else args.azimuth
            if args.cmd == "when":
                out = sky.when(args.star, _lat(args), quantity, value, args.side, args.from_year, args.to_year, horizon_alt=args.horizon,
                               catalogue=args.catalogue)
            else:
                window = sky.baseline_window(args.year)
                out = {"matches": sky.matches(_lat(args), args.year, quantity, value, args.tolerance, args.side, args.horizon, catalogue=args.catalogue),
                       "baseline": sky.baseline(_lat(args), quantity, value, args.tolerance, args.side, horizon_alt=args.horizon,
                                                catalogue=args.catalogue, **window)}
    except sky.SkyError as exc:
        sys.exit(str(exc))

    if args.json:
        print(json.dumps(out, indent=1))
        return
    if args.cmd == "sky":
        print(f"{out['year_label']}, latitude {out['lat']}. Obliquity {out['obliquity']}°. March equinox Sun in {out['equinox_constellation']}.")
        for k, v in out["sun"].items():
            print(f"  Sun, {k.replace('_', ' ')}: rises at {v['rising_azimuth']}°, {'noon altitude ' + str(v['noon_altitude']) + '°' if v['noon_altitude'] is not None else 'below the horizon at noon'}")
        if out["deep_time"]:
            print(f"  Earth model: {out['earth_model']['note']}")
        for st in out["stars"][:60]:
            up = st["upper_culmination"]
            rise = f"rises at {st['rising_azimuth']}°" if st["rising_azimuth"] is not None else ("never sets" if st["never_sets"] else "never rises")
            cul = f"culminates {up['alt']}° {up['side']}" if up else "never culminates above the horizon"
            extra = f"  mag then {st['vmag_then']}, ±{st['uncertainty_deg']}°" if "uncertainty_deg" in st else ""
            print(f"  {st['name']:<24} dec {st['dec']:>8.3f}  {rise:<16} {cul}  ({st['constellation']}){extra}")
        if len(out["stars"]) > 60:
            print(f"  ... and {len(out['stars']) - 60} more (use --json for all)")
    elif args.cmd == "when":
        yrs = ", ".join(c["year_label"] for c in out["crossings"]) or "never in this period"
        print(f"{out['star']} {out['quantity'].replace('_', ' ')} = {out['target']}: {yrs}.")
        if out["closest"]:
            print(f"Closest: {out['closest']['year_label']}, off by {out['closest']['off_by']}°.")
    elif args.cmd == "matches":
        print("Stars within tolerance:", ", ".join(f"{m['name']} ({m['off_by']:+}°)" for m in out["matches"]) or "none")
        b = out["baseline"]
        print(f"Across {b['years_sampled']} sampled years, {b['share_with_a_match'] * 100:.0f}% had at least one of {b['stars_checked']} stars within {b['tolerance']}°.")
    else:
        for r in out["rows"]:
            fits = ", ".join(c["year_label"] for c in r["fits_in"]) or "never in this period"
            print(f"{r['label']}: {r['star']} fits in {fits}")
            for a in r["at_years"]:
                print(f"   {a['year_label']}: {a['value']}° (off by {a['off_by']}°); other stars within tolerance: {', '.join(a['other_stars_within_tolerance']) or 'none'}")
        j = out["joint_baseline"]
        print(f"Some bright star fits every direction at once in {j['share_of_centuries'] * 100:.1f}% of {j['centuries_sampled']} centuries "
              f"({j['stars_checked']} stars checked): {', '.join(j['matching_centuries']) or 'none'}.")
        f = out["joint_baseline_full"]
        if f:
            print(f"With every star to magnitude {f['brighter_than']:g} ({f['stars_checked']}), it is {f['share_of_centuries'] * 100:.1f}%.")


if __name__ == "__main__":
    main()
