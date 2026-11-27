"""Leg-level statistics for a round (beyond the exact expected value from analyze_exact.py):
on-time rate, aborts/timeouts, arrival error vs model time, shared-zone delays, localization error at goal (perception
rounds), min robot-pedestrian clearance, min wall clearance (Willow). Usage: analyze_extra.py <mode> [layouts]"""
import json, sys, glob, os
import numpy as np

MODE = sys.argv[1]
B = f"/home/claude/gz/multi/exact/{MODE}"
lays = sys.argv[2:] or sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob(f"{B}/*/gazebo_results.json"))
legs, shared, le, ped, wall, mind = [], [], [], [], [], []
for L in lays:
    p = f"{B}/{L}/gazebo_results.json"
    if not os.path.exists(p): continue
    for r in json.load(open(p)):
        zc = {}
        for l in r["legs"]: zc[l["zone"]] = zc.get(l["zone"], 0) + 1
        for l in r["legs"]:
            legs.append(l)
            if zc[l["zone"]] >= 2 and l["status"] == "succeeded": shared.append(l["arrival"] - l["model_time"])
            if l.get("loc_err") is not None: le.append(l["loc_err"])
        if r.get("min_ped_dist") is not None: ped.append(r["min_ped_dist"])
        if r.get("min_wall_clearance") is not None: wall.append(r["min_wall_clearance"])
        if r.get("min_pair_dist") is not None and r.get("concurrent"): mind.append(r["min_pair_dist"])
n = len(legs)
st = {}
for l in legs: st[l["status"]] = st.get(l["status"], 0) + 1
ok = [l for l in legs if l["status"] == "succeeded"]
err = np.array([l["arrival"] - l["model_time"] for l in ok]) if ok else np.zeros(0)
out = dict(mode=MODE, layouts=lays, legs=n, status=st, on_time=sum(l["on_time"] for l in legs),
           late=sum(1 for l in ok if not l["on_time"]),
           arrival_minus_model=dict(mean=float(err.mean()) if len(err) else None, p95=float(np.quantile(err, .95)) if len(err) else None,
                                    max=float(err.max()) if len(err) else None),
           shared_zone_delay=dict(n=len(shared), p95=float(np.quantile(shared, .95)) if shared else None, max=max(shared) if shared else None),
           loc_err=dict(n=len(le), mean=float(np.mean(le)) if le else None, p95=float(np.quantile(le, .95)) if le else None, max=max(le) if le else None),
           min_ped_dist=dict(n=len(ped), min=min(ped) if ped else None, p05=float(np.quantile(ped, .05)) if ped else None),
           min_wall_clearance=dict(n=len(wall), min=min(wall) if wall else None),
           min_robot_dist=min(mind) if mind else None)
json.dump(out, open(f"{B}/extra_summary.json", "w"), indent=1)
print(json.dumps(out, indent=1))
