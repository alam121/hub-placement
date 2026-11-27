import json, numpy as np
from scipy import stats
base = {l['layout']: l for l in json.load(open('exact/verified/summary.json'))['layouts']}
def row(mode):
    S = json.load(open(f'exact/{mode}/summary.json')); L = {l['layout']: l for l in S['layouts']}
    pl, re, ex = [], [], 0
    for k in sorted(base):
        l = L.get(k, base[k]) if k in L else base[k]
        if k not in L and mode != 'verified':
            # warehouse2/3: no robot motion in any dispatch -> realized = planned
            g = l['model_gain']; r = g
        else:
            g = l['model_gain']; r = float(np.mean(l['realized_gain']))
        pl.append(g); re.append(r); ex += abs(r - g) < 1e-6
    ci = lambda a: stats.t.ppf(.975, len(a)-1)*np.std(a, ddof=1)/np.sqrt(len(a))
    s = S['summary']
    print(f"{mode:12s} legs {s['on_time']}/{s['legs']} planned {np.mean(pl):.1f}+-{ci(pl):.1f} nav2 {np.mean(re):.1f}+-{ci(re):.1f} gain>0 {sum(r>0 for r in re)}/15 exact {ex}/15 disp {s['dispatches']} conc {s['concurrent_dispatches']}")
for m in ['verified', 'perc', 'verified_sp', 'sp_perc']: row(m)
