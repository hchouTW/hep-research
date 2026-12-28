"""Adds the counts of toys.py and applies the gates of the card. Usage: add.py OUT_FOLDER"""
import glob, json, sys
tot, conf, sec = {}, None, 0
for f in glob.glob(sys.argv[1] + "/toys.*.json"):
    d = json.load(open(f)); conf = d["conf"]; sec += d["seconds"]
    for c, r in d["res"].items():
        t = tot.setdefault(int(c), dict.fromkeys(r, 0))
        for k, v in r.items(): t[k] += v
ok = True
for c, t in sorted(tot.items()):
    n, rate = t["n"], t["hits"] / t["n"]
    if c == 100: name, gate, good = "S4 power", ">= 0.95", rate >= 0.95
    else:
        s, ratio, kind = conf[c]; name = f"{ {'plain':'S1','group':'S2','group-signed':'S2','ungrouped-control':'S3','rare':'S6'}[kind]} {s} seeds, ratio {ratio}, {kind}"
        lim = 0.12 if s == 3 else 0.09
        gate, good = ("> 0.09", rate > 0.09) if kind == "ungrouped-control" else ("reported", True) if kind == "rare" else (f"<= {lim}", rate <= lim)
    ok &= good
    print(f"{name:42s} {t['hits']:4d}/{n:<4d} {rate:.4f} {gate:9s} {'pass' if good else 'FAIL'}  true var {t['d2']/n-(t['d']/n)**2:.3e}  mean Vt {t['vt']/n:.3e} Vs {t['vs']/n:.3e} dof {t['dof']/n:.1f}")
print("all gates:", "pass" if ok else "FAIL", " CPU seconds:", round(sec)); sys.exit(not ok)
