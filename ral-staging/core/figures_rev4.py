"""Per-layout planned vs Nav2-realized gain: model reachability, slack-verified (ground-truth pose, 3 runs) and the
full-realism round (slack-verified + interference-aware service points + AMCL/lidar/odometry drift + 6 pedestrians)."""
import json
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams.update({"font.family": "serif", "font.size": 7.5, "axes.linewidth": 0.6, "pdf.fonttype": 42})
INK, MUTED, GRID = "#1f1f1e", "#6b6a65", "#d9d8d2"
C_MODEL, C_VER = "#eb6834", "#2a78d6"
B = "/home/claude/gz/multi/exact"
def rows(m):
    return {r["layout"]: r for r in json.load(open(f"{B}/{m}/summary.json"))["layouts"]}
RM, RV, RF = rows("model"), rows("verified_all"), rows("sp_perc")
for L in RV:                                   # layouts with no robot motion in any dispatch: realized = planned
    if L not in RF: RF[L] = dict(model_gain=RV[L]["model_gain"], realized_gain=[RV[L]["model_gain"]])
fig, ax = plt.subplots(figsize=(3.45, 2.35))
lim = (-21, 30)
ax.axhline(0, color=GRID, lw=0.6, zorder=0); ax.axvline(0, color=GRID, lw=0.6, zorder=0)
ax.plot(lim, lim, color=MUTED, lw=0.8, ls=(0, (4, 3)), zorder=1)
ax.text(18.3, 20.2, "realized = planned", fontsize=6.3, color=MUTED, ha="right")
S = ((RM, C_MODEL, "o", "white", 22, "model reach."), (RV, C_VER, "s", "white", 22, "slack-verified"),
     (RF, INK, "D", INK, 13, "+ service pts, AMCL, peds"))
for R, col, mk, fc, sz, lab in S:
    xs = np.array([R[L]["model_gain"] for L in R]); ys = np.array([np.mean(R[L]["realized_gain"]) for L in R])
    ax.scatter(xs, ys, s=sz, marker=mk, facecolor=fc, edgecolor=col, lw=1.0, zorder=3, label=lab)
ann = [(RM, "office4", "office 4: low-slack arcs", (6.5, -17.5)), (RV, "warehouse4", "warehouse 4: fixed\nbaseline's arc fails", (6.5, 25.5)),
       (RV, "office0", "office 0: converging", (12.6, -6.5)), (RF, "campus0", "campus 0: corner gap\nunder AMCL", (0.6, -12.0))]
for R, L, t, (tx, ty) in ann:
    x, y = R[L]["model_gain"], np.mean(R[L]["realized_gain"])
    ax.annotate(t, (x, y), (tx, ty), fontsize=6.3, color=INK, ha="left", va="center",
                arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.5, shrinkA=1, shrinkB=4))
ax.set_xlim(-1, 18.5); ax.set_ylim(*lim)
ax.set_xlabel("planned gain over best fixed staging (%)"); ax.set_ylabel("Nav2-realized gain (%)")
for s_ in ("top", "right"): ax.spines[s_].set_visible(False)
ax.tick_params(width=0.6, length=2.5)
fig.legend(*ax.get_legend_handles_labels(), loc="upper center", ncol=3, fontsize=6.0, frameon=False, handletextpad=0.2, columnspacing=0.8)
fig.tight_layout(pad=0.3, rect=(0, 0, 1, 0.92))
fig.savefig("/home/claude/ral/paper/fig_nav2_layouts.pdf"); fig.savefig("/home/claude/ral/fig_nav2_layouts.png", dpi=220)
print("ok")
