#!/usr/bin/env python3
"""Episode-cluster bootstrap of the L3 P_S metrics (EVALUATOR-ONLY, descriptive; journal L3-sequential 03/12, negative-result
package). Resamples episodes (decisions of one episode are not independent) and reports 95 % intervals of pooled AUC,
Brier and top-1 on mixed-label decisions for full (L3), area only, and the crop fix.

  .venv/bin/python -I tools/objectnav/l3/layout_ps_bootstrap.py --rows runs/objectnav/l3-layout/L3_PS_FIX.jsonl \
      --out runs/objectnav/l3-layout/L3_PS_BOOTSTRAP.txt
"""
import argparse, collections as C, json, sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from layout_ps import auc  # noqa: E402


def metrics(rows, key):
    mk = [r for r in rows if r['marked']]
    D = C.defaultdict(list)
    for r in mk: D[(r['_rep'], r['dec'])].append(r)
    mixed = [x for x in D.values() if any(r['pos'] for r in x) and not all(r['pos'] for r in x)]
    return (auc([r[key] for r in mk], [r['pos'] for r in mk]), float(np.mean([(r[key] - r['pos']) ** 2 for r in rows])),
            float(np.mean([max(x, key=lambda r: r[key])['pos'] for x in mixed])) if mixed else float('nan'),
            float(np.mean([np.mean([r['pos'] for r in x]) for x in mixed])) if mixed else float('nan'), len(mixed))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--rows', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--n', type=int, default=2000); ap.add_argument('--seed', type=int, default=0)
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(a.rows)]
    by = C.defaultdict(list)
    for r in rows: r['_rep'] = 0; by[r['uid']].append(r)
    eps = sorted(by); rng = np.random.default_rng(a.seed)
    mk = [r for r in rows if r['marked']]
    D = C.defaultdict(list)
    for r in mk: D[r['dec']].append(r)
    mixed_eps = {x[0]['uid'] for x in D.values() if any(r['pos'] for r in x) and not all(r['pos'] for r in x)}
    L = ['L3 P_S episode-cluster bootstrap (%d resamples, seed %d): %d episodes, %d decisions, %d marked branches; '
         'mixed-label decisions from %d episodes' % (a.n, a.seed, len(eps), len(D), len(mk), len(mixed_eps))]
    for key, name in (('P_full', 'L3 full'), ('P_area', 'area only'), ('P_fix', 'crop fix')):
        point = metrics(rows, key); bs = []
        for _ in range(a.n):
            samp = []
            for k, u in enumerate(rng.choice(eps, len(eps))):
                samp += [dict(r, _rep=k) for r in by[u]]
            bs.append(metrics(samp, key))
        bs = np.array([b[:4] for b in bs], float)
        lo, hi = np.nanpercentile(bs, 2.5, 0), np.nanpercentile(bs, 97.5, 0)
        L.append('  %-9s AUC %.3f [%.3f, %.3f]  Brier %.4f [%.4f, %.4f]  top-1 mixed %.3f [%.3f, %.3f] vs random %.3f (n %d)' % (
            name, point[0], lo[0], hi[0], point[1], lo[1], hi[1], point[2], lo[2], hi[2], point[3], point[4]))
    d = []
    for _ in range(a.n):
        samp = []
        for k, u in enumerate(rng.choice(eps, len(eps))):
            samp += [dict(r, _rep=k) for r in by[u]]
        d.append(metrics(samp, 'P_fix')[0] - metrics(samp, 'P_full')[0])
    L.append('  AUC crop fix - L3 full: %+.3f [%+.3f, %+.3f]' % (np.nanmean(d), np.nanpercentile(d, 2.5), np.nanpercentile(d, 97.5)))
    txt = '\n'.join(L); print(txt); Path(a.out).write_text(txt + '\n')


if __name__ == '__main__':
    main()
