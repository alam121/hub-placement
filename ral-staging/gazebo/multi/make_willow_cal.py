"""Single-robot Nav2 calibration of Willow reachability: one dispatch per arc that passes the model slack rule
(slack >= 3.82 s); robot 0 drives dock i -> zone j alone, robots 1-2 park at the two sites farthest from both.
Output round: exact/willow_cal/willow<L>. Usage: make_willow_cal.py [layouts]"""
import sys, os, json, math, shutil
import numpy as np
sys.path.insert(0, "/home/claude/ral")
from sim import scenario
B = "/home/claude/gz/multi/exact"
P95 = json.load(open("/home/claude/gz/near_deadline.json"))["summary"]["abs_err_s_p95"]
for L in (map(int, sys.argv[1:]) if len(sys.argv) > 1 else range(5)):
    sc = scenario("willow", 700 + L, density=0.20, priority="skewed", c=1)
    s, d = f"{B}/verified/willow{L}", f"{B}/willow_cal/willow{L}"
    if os.path.exists(d): shutil.rmtree(d)
    shutil.copytree(s, d, ignore=shutil.ignore_patterns("logs", "gazebo_results.json"))
    cfg = json.load(open(f"{d}/pairs.json")); H = sc["obst"].shape[0]; R = 0.1
    xy = lambda p: ((p[1] + 0.5) * R, (H - p[0] - 0.5) * R)
    sites = [xy(p) for p in sc["sites"]]; zones = [xy(p) for p in sc["zones"]]
    slack = sc["dl_mat"] - (sc["Dsz"] / sc["speed"] + sc["service"])
    pairs = []
    for i, j in zip(*np.where((sc["A"] == 1) & (slack >= P95))):
        far = sorted((k for k in range(len(sites)) if k != i), key=lambda k: -min(math.dist(sites[k], sites[i]), math.dist(sites[k], zones[j])))[:2]
        docks = [int(i)] + [int(k) for k in far]
        pairs.append(dict(d=-1, a=-1, prob_la=0.0, prob_fixed=0.0, docks=docks, dock_xy=[sites[k] for k in docks], attack=[], served=[], model_value=0.0,
                          route=[dict(robot=0, dock=int(i), zone=int(j), zone_xy=zones[j], offset_m=0.0,
                                      model_time=float(sc["Dsz"][i, j] / sc["speed"]), deadline=float(sc["dl_mat"][i, j]) - sc["service"])]))
    cfg["pairs"] = pairs; cfg["mode"] = "willow_cal"
    json.dump(cfg, open(f"{d}/pairs.json", "w"), indent=1)
    for k in range(3):
        p = open(f"{d}/nav2_r{k}.yaml").read().replace(f"/exact/verified/willow{L}/", f"/exact/willow_cal/willow{L}/")
        open(f"{d}/nav2_r{k}.yaml", "w").write(p)
    w = open(f"{d}/world.sdf").read().replace(f"{s}/", f"{d}/"); open(f"{d}/world.sdf", "w").write(w)
    print(L, "arcs", len(pairs))
