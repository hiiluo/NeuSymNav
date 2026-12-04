#!/usr/bin/env python3
"""House grammar: does portal geometry tell which branch leads to the requested room? (EVALUATOR-ONLY, offline; journal
L3-sequential 04/12 pre-registration "Ngữ pháp ngôi nhà"). Features come from layout_ps.py rows (field `gram`, runtime map
only); labels are the L3 ones. Rules written before the run:
  private {bedroom, bathroom, utility, office}: +1 if portal width <= 1.1 m (a door), +1 if the current room is corridor-like
  social  {living_room, dining_room, kitchen}:  +1 if width > 1.1 m (wide opening), +1 if open_behind >= 0.5
  hallway: 0. Several types: max. g in {0, 1, 2}, ties broken by -distance * 1e-3.
Also: per-feature AUC by group, combination with H2 peek (mean percentile rank), episode-cluster bootstrap.

  .venv/bin/python -I tools/objectnav/l3/layout_grammar.py --rows runs/objectnav/l3-layout/L3_PS_GRAMMAR.jsonl \
      --peek runs/objectnav/l3-layout/H2_PEEK.jsonl --out runs/objectnav/l3-layout/GRAMMAR.txt
"""
import argparse, collections as C, json, sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from layout_ps import auc  # noqa: E402

PRIVATE = {'bedroom', 'bathroom', 'utility', 'office'}
SOCIAL = {'living_room', 'dining_room', 'kitchen'}
DOOR_M = 1.1


def g_score(types, g):
    best = 0
    for t in types:
        if t in PRIVATE:
            v = (g['w_m'] <= DOOR_M) + bool(g['corridor'])
        elif t in SOCIAL:
            v = (g['w_m'] > DOOR_M) + (g['open_behind'] >= 0.5)
        else:
            v = 0
        best = max(best, v)
    return best - 1e-3 * g['dist']


def prank(x):
    x = np.asarray(x, float); return np.argsort(np.argsort(x)) / max(len(x) - 1, 1)


def metrics(rows, key):
    D = C.defaultdict(list)
    for r in rows: D[(r.get('_rep', 0), r['dec'])].append(r)
    mixed = [x for x in D.values() if any(r['pos'] for r in x) and not all(r['pos'] for r in x)]
    return auc([r[key] for r in rows], [r['pos'] for r in rows]), \
        (float(np.mean([max(x, key=lambda r: r[key])['pos'] for x in mixed])) if mixed else float('nan')), len(mixed)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--rows', required=True); ap.add_argument('--peek', required=True)
    ap.add_argument('--out', required=True); ap.add_argument('--boot', type=int, default=2000)
    a = ap.parse_args()
    peek = {(r['uid'], r['dec'], r['b']): r['P_alt'] for r in map(json.loads, open(a.peek))}
    rows = [r for r in map(json.loads, open(a.rows)) if r['marked'] and r.get('gram')]
    for r in rows:
        r['g'] = g_score(r['types'], r['gram']); r['peek'] = peek.get((r['uid'], r['dec'], r['b']))
    rows = [r for r in rows if r['peek'] is not None]
    pg, pp = prank([r['g'] for r in rows]), prank([r['peek'] for r in rows])
    for r, x, y in zip(rows, pg, pp): r['g+peek'] = (x + y) / 2
    L = ['House grammar (evaluator-only): %d marked branches with features and peek score, %d positive' % (len(rows), sum(r['pos'] for r in rows))]
    by = C.defaultdict(list)
    for r in rows: by[r['uid']].append(r)
    eps = sorted(by); rng = np.random.default_rng(0); res = {}
    for k in ('g', 'peek', 'g+peek'):
        pt = metrics(rows, k); bs = []
        for _ in range(a.boot):
            samp = []
            for j, u in enumerate(rng.choice(eps, len(eps))):
                samp += [dict(r, _rep=j) for r in by[u]]
            bs.append(metrics(samp, k)[:2])
        bs = np.array(bs, float); lo, hi = np.nanpercentile(bs, 2.5, 0), np.nanpercentile(bs, 97.5, 0); res[k] = pt
        L.append('  %-7s AUC %.3f [%.3f, %.3f]  top-1 mixed %.3f [%.3f, %.3f] (n %d)' % (k, pt[0], lo[0], hi[0], pt[1], lo[1], hi[1], pt[2]))
    L.append('per feature, by instruction group (AUC; n branches / positives):')
    for grp, S in (('private', PRIVATE), ('social', SOCIAL)):
        R = [r for r in rows if set(r['types']) & S]
        if not R: continue
        L.append('  %-7s n %d / %d: narrow(w<=1.1) %.3f, -width %.3f, corridor %.3f, open_behind %.3f, -dist %.3f, g %.3f' % (
            grp, len(R), sum(r['pos'] for r in R), auc([r['gram']['w_m'] <= DOOR_M for r in R], [r['pos'] for r in R]),
            auc([-r['gram']['w_m'] for r in R], [r['pos'] for r in R]), auc([r['gram']['corridor'] for r in R], [r['pos'] for r in R]),
            auc([r['gram']['open_behind'] for r in R], [r['pos'] for r in R]), auc([-r['gram']['dist'] for r in R], [r['pos'] for r in R]),
            auc([r['g'] for r in R], [r['pos'] for r in R])))
    w = np.array([r['gram']['w_m'] for r in rows])
    L.append('portal width (m) percentiles 10/50/90: %.2f / %.2f / %.2f; corridor share %.2f; g distribution %s' % (
        *np.percentile(w, [10, 50, 90]), np.mean([r['gram']['corridor'] for r in rows]), dict(C.Counter(round(r['g']) for r in rows))))
    rho = np.corrcoef(pg, pp)[0, 1]
    L.append('rank correlation g vs peek: %.2f' % rho)
    ok = res['g'][0] >= 0.60 and res['g+peek'][0] >= 0.72
    L.append('GATE: g AUC %.3f (>= 0.60) and g+peek AUC %.3f (>= 0.72) -> %s' % (res['g'][0], res['g+peek'][0], 'PASS' if ok else 'FAIL'))
    txt = '\n'.join(L); print(txt); Path(a.out).write_text(txt + '\n')


if __name__ == '__main__':
    main()
