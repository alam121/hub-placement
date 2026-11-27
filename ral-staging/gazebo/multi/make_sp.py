"""Interference-aware service points: for every zone served by >= 2 robots, choose the robot -> service-point
assignment that maximizes the clearance between each later robot's final approach (last 10 m of its planned path,
robots ordered by nominal arrival) and the points where earlier robots are already parked. Candidates: up to 5 free
points within 3 m (1.4 m apart). Everything else (pairs, reachability, worlds, Nav2) is copied unchanged.
Usage: make_sp.py <src_round> <dst_round> [layouts...]"""
import sys, os, json, math, heapq, itertools, shutil, glob
sys.path.insert(0, "/home/claude/ral")
from sim import scenario

SRC, DST = sys.argv[1], sys.argv[2]
B = "/home/claude/gz/multi/exact"
lays = sys.argv[3:] or sorted(os.path.basename(p.rstrip("/")) for p in glob.glob(f"{B}/{SRC}/*/") if "willow" not in p)
TAIL = 10.0


def grid_path(ob, a, b):
    H, W = ob.shape; dist = {a: 0.0}; prev = {}; pq = [(0.0, a)]
    while pq:
        d, u = heapq.heappop(pq)
        if u == b: break
        if d > dist[u]: continue
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == dc == 0: continue
                v = (u[0] + dr, u[1] + dc)
                if not (0 <= v[0] < H and 0 <= v[1] < W) or ob[v]: continue
                if dr and dc and (ob[u[0] + dr, u[1]] or ob[u[0], u[1] + dc]): continue
                nd = d + math.hypot(dr, dc)
                if nd < dist.get(v, 1e18): dist[v] = nd; prev[v] = u; heapq.heappush(pq, (nd, v))
    if b not in dist: return None
    p = [b]
    while p[-1] != a: p.append(prev[p[-1]])
    return p[::-1]


def tail_pts(ob, H, site, goal_xy):
    g = (int(H - goal_xy[1]), int(goal_xy[0]))
    if ob[g]: return None
    pts = grid_path(ob, tuple(site), g)
    if pts is None: return None
    xy = [(c + 0.5, H - r - 0.5) for r, c in pts]; out = []; acc = 0.0
    for a, b in zip(xy[::-1][:-1], xy[::-1][1:]):
        acc += math.dist(a, b); out.append(b)
        if acc > TAIL: break
    return out + [tuple(goal_xy)]


summary = []
for L in lays:
    kind, lay = L[:-1], int(L[-1])
    sc = scenario(kind, 700 + lay, density=0.20, priority="skewed", c=1)
    ob = sc["obst"].astype(bool); H, W = ob.shape
    s, d = f"{B}/{SRC}/{L}", f"{B}/{DST}/{L}"
    if os.path.exists(d): shutil.rmtree(d)
    shutil.copytree(s, d, ignore=shutil.ignore_patterns("logs", "gazebo_results.json"))
    cfg = json.load(open(f"{d}/pairs.json"))
    for pr in cfg["pairs"]:
        groups = {}
        for i, leg in enumerate(pr["route"]): groups.setdefault(leg["zone"], []).append(i)
        for z, idx in groups.items():
            if len(idx) < 2: continue
            zr, zc = sc["zones"][z]; zxy = ((zc + 0.5), (H - zr - 0.5))
            cand = [zxy]
            for r_ in sorted(((r, c) for r in range(max(1, zr - 3), min(H - 1, zr + 4)) for c in range(max(1, zc - 3), min(W - 1, zc + 4))
                              if (~ob[r - 1:r + 2, c - 1:c + 2]).all()), key=lambda rc: math.hypot(rc[0] - zr, rc[1] - zc)):
                p = (r_[1] + 0.5, H - r_[0] - 0.5)
                if all(math.dist(p, q) >= 1.4 for q in cand): cand.append(p)
                if len(cand) == 5: break
            order = sorted(idx, key=lambda i: pr["route"][i]["model_time"])
            best = None
            for perm in itertools.permutations(range(len(cand)), len(order)):
                tails = {}; ok = True
                for k, i in enumerate(order):
                    t = tail_pts(ob, H, sc["sites"][pr["route"][i]["dock"]], cand[perm[k]])
                    if t is None: ok = False; break
                    tails[k] = t
                if not ok: continue
                clear = min((min(math.dist(pt, cand[perm[e]]) for pt in tails[k]) for k in range(1, len(order)) for e in range(k)), default=9.0)
                extra = sum(math.dist(cand[perm[k]], zxy) for k in range(len(order)))
                key = (min(clear, 1.25), -extra, clear)          # clearance first (capped at the 1.25 m rule), then short offsets
                if best is None or key > best[0]: best = (key, perm, clear)
            before = []
            for k in range(1, len(order)):
                t = tail_pts(ob, H, sc["sites"][pr["route"][order[k]]["dock"]], pr["route"][order[k]]["zone_xy"])
                if t: before.append(min(math.dist(pt, pr["route"][order[e]]["zone_xy"]) for pt in t for e in range(k)))
            for k, i in enumerate(order):
                pr["route"][i]["zone_xy"] = list(cand[best[1][k]]); pr["route"][i]["offset_m"] = math.dist(cand[best[1][k]], zxy)
            summary.append(dict(layout=L, zone=z, robots=len(order), clear_before=min(before) if before else None, clear_after=best[2]))
    json.dump(cfg, open(f"{d}/pairs.json", "w"), indent=1)
    for k in range(3):
        p = open(f"{d}/nav2_r{k}.yaml").read().replace(f"/exact/{SRC}/{L}/", f"/exact/{DST}/{L}/")
        open(f"{d}/nav2_r{k}.yaml", "w").write(p)
json.dump(summary, open(f"{B}/{DST}_service_points.json", "w"), indent=1)
cb = [s_["clear_before"] for s_ in summary if s_["clear_before"] is not None]; ca = [s_["clear_after"] for s_ in summary]
print("shared-zone groups", len(summary), "| approach clearance < 1.25 m: before", sum(c < 1.25 for c in cb), "after", sum(c < 1.25 for c in ca))
