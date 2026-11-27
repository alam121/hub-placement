"""Geometry-based leakage: adversary cameras with line of sight to docks.
Camera c sees dock i if i is within R m and the straight segment between them is obstacle-free on the map.
Per shift, each camera that has a dock in view detects it with probability rho. Conservatively, a sighting of any
open dock reveals the configuration, so q_d = 1 - prod_{i in d} (1 - o_i), o_i = 1 - (1 - rho)^{#cameras seeing i}.
Value: V_x = min_w sum_d x_d (1 - q_d) U(d,w) + sum_d x_d q_d mu_d  (the blind attacker best-responds to the
posterior given no sighting), an LP of the same form as the scalar-q case.
Policies evaluated under the geometric leakage: best fixed; x*(0); x*(qbar) optimized for one global estimate
qbar = mean_d q_d (an operator who uses a scalar q); and the geometry-aware optimum. 15 sparse layouts, m=3, c=1.
Closed loop (n_cam = 2): 1000 paired shifts per layout and policy, observation drawn per configuration."""
import json, sys
import numpy as np
from sim import scenario, Sim
from leakage import solve_q, _cg

R_CAM, RHO = 20.0, 0.5


def los(obst, a, b):
    (r0, c0), (r1, c1) = a, b
    n = int(max(abs(r1 - r0), abs(c1 - c0))) * 2 + 1
    for t in np.linspace(0, 1, n):
        r, c = int(round(r0 + t * (r1 - r0))), int(round(c0 + t * (c1 - c0)))
        if obst[r, c]:
            return False
    return True


def leak_vector(sc, P_cfg, n_cam, seed):
    rng = np.random.default_rng(seed)
    free = np.argwhere(~sc["obst"].astype(bool))
    cams = [tuple(free[rng.integers(len(free))]) for _ in range(n_cam)]
    sites = sc["sites"]
    seen = np.zeros(len(sites), int)
    for cam in cams:
        for i, s in enumerate(sites):
            if np.hypot(cam[0] - s[0], cam[1] - s[1]) <= R_CAM and los(sc["obst"], cam, s):
                seen[i] += 1
    o = 1 - (1 - RHO) ** seen
    q = np.array([1 - np.prod([1 - o[i] for i in d]) for d in P_cfg])
    return q, o, cams


def solve_geo(U, mu, q):
    D = U.shape[0]
    Aeq = np.r_[np.ones(D), 0.0][None, :]
    sol, val = _cg((1 - q)[:, None] * U, q * mu, [1.0], extra_eq=(Aeq, np.array([1.0])))
    x = np.clip(sol[:D], 0, None); return x / x.sum()


def V_geo(U, mu, q, x):
    return float((((1 - q) * x) @ U).min() + (q * x) @ mu)


def main():
    rows = []
    for kind in ("warehouse", "office", "campus"):
        for lay in range(5):
            sc = scenario(kind, 700 + lay, density=0.20, priority="skewed", c=1); s = Sim(sc, 3)
            U, mu = s.U, s.mvec; P = float(mu.max())
            fixed = np.zeros(len(U)); fixed[int(np.argmax(mu))] = 1
            for n_cam in (1, 2, 4):
                q, o, cams = leak_vector(sc, s.P, n_cam, 9000 + 100 * n_cam + lay + 17 * len(kind))
                qbar = float(q.mean())
                pols = {"fixed": fixed, "x*(0)": solve_q(U, 0.0, mu)["x"], "x*(qbar)": solve_q(U, qbar, mu)["x"], "geo": solve_geo(U, mu, q)}
                r = dict(map=kind, layout=lay, n_cam=n_cam, qbar=qbar, docks_seen=int((o > 0).sum()), P=P)
                for name, x in pols.items():
                    r[name] = 100 * (V_geo(U, mu, q, x) - P) / P
                r["geo_support_mean_q"] = float((pols["geo"] @ q)); r["qbar_support_mean_q"] = float(pols["x*(qbar)"] @ q)
                if n_cam == 2:
                    r["q_vec"] = q.tolist(); r["x"] = {k: v.tolist() for k, v in pols.items()}
                rows.append(r)
            print(kind, lay, [(r["n_cam"], round(r["qbar"], 2), round(r["geo"], 1), round(r["x*(qbar)"], 1)) for r in rows[-3:]], flush=True)
    json.dump(rows, open("camera_study.json", "w"), indent=1)


def closed_loop():
    rows = json.load(open("camera_study.json"))
    out = []
    for r in [r for r in rows if r["n_cam"] == 2]:
        sc = scenario(r["map"], 700 + r["layout"], density=0.20, priority="skewed", c=1); s = Sim(sc, 3)
        q = np.array(r["q_vec"]); seed = 4242 + r["layout"] + 31 * len(r["map"])
        res = {name: s.run(np.array(x), q, 1000, seed)["mean"] for name, x in r["x"].items()}
        out.append(dict(map=r["map"], layout=r["layout"], **{k: 100 * (v - res["fixed"]) / res["fixed"] for k, v in res.items()}))
        print(out[-1], flush=True)
    json.dump(out, open("camera_closed_loop.json", "w"), indent=1)


if __name__ == "__main__":
    closed_loop() if len(sys.argv) > 1 and sys.argv[1] == "closed" else main()
