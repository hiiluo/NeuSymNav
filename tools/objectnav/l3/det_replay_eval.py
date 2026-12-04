#!/usr/bin/env python3
"""Recall study on det_replay.py output (EVALUATOR-ONLY; journal L3-sequential 02/12, detector track D).

Groups an episode's replayed detections into pseudo-candidates (greedy, world centroid within --merge-m in the floor
plane, same level), keeps the --max-crops highest-scored crops per group and accepts a group for target T when it has
>= 2 crops and the label_ns posterior (SigLIP2 mean crop, S0 prompts, tau 0.01) gives P(T) >= --theta. Compares
detection pools:
  A  goal labels (CONFUSABLE) at score >= 0.25          (what the runtime memory gets)
  B  A + goal labels at 0.10 - 0.25                     (low_conf floor for every NS class)
  C  A + near-miss labels (bench/stool -> chair, ...)  at >= 0.25
  D  B + C
Episode proxy: the earliest accepted group (first step) has GT class T ('ok') / not ('wrong') / no group ('none');
'goal' counts episodes whose earliest accepted group is an annotated goal instance (gt_id among the episode goals).

  .venv/bin/python -I tools/objectnav/l3/det_replay_eval.py O1/DETS.npz [O2/DETS.npz ...] --kind objectnav
"""
import argparse, collections as C, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
import label_posterior_eval as E  # noqa: E402
from cand_gt import GT_CLASS  # noqa: E402
from det_replay import NEAR, GOAL_LABELS  # noqa: E402


def groups(rows, merge_m):
    out = []
    for r in sorted(rows, key=lambda r: r['step']):
        for g in out:
            if np.linalg.norm(g['xyz'][:2] - r['xyz'][:2]) <= merge_m and abs(g['xyz'][2] - r['xyz'][2]) <= 1.0:
                g['m'].append(r); n = len(g['m']); g['xyz'] = g['xyz'] + (r['xyz'] - g['xyz']) / n
                break
        else:
            out.append(dict(xyz=np.array(r['xyz'], float), m=[r]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dets', nargs='+')
    ap.add_argument('--kind', default='objectnav')
    ap.add_argument('--theta', type=float, default=0.6)
    ap.add_argument('--merge-m', type=float, default=0.6)
    ap.add_argument('--max-crops', type=int, default=8)
    a = ap.parse_args()
    from cand_table import goal_ids
    gids = goal_ids(a.kind, 'dev')
    idx, temb = E.text_bank()
    eps = C.defaultdict(list)
    for f in a.dets:
        z = np.load(f)
        for i in range(len(z['uid'])):
            eps[(f, str(z['uid'][i]))].append(dict(target=str(z['target'][i]), step=int(z['step'][i]), label=str(z['label'][i]),
                                                   score=float(z['score'][i]), xyz=z['xyz'][i].astype(float),
                                                   gt_id=int(z['gt_id'][i]), gt=GT_CLASS.get(str(z['gt_name'][i]), 'other' if z['gt_name'][i] else 'none'),
                                                   emb=z['emb'][i].astype(np.float32)))
    pools = {'A': lambda r: r['label'] in GOAL_LABELS[r['target']] and r['score'] >= 0.25,
             'B': lambda r: r['label'] in GOAL_LABELS[r['target']] and r['score'] >= 0.10,
             'C': lambda r: (r['label'] in GOAL_LABELS[r['target']] or r['label'] in NEAR[r['target']]) and r['score'] >= 0.25,
             'D': lambda r: (r['label'] in GOAL_LABELS[r['target']] or r['label'] in NEAR[r['target']]) and r['score'] >= 0.10}
    for name, keep in pools.items():
        res = C.Counter(); byT = C.defaultdict(C.Counter)
        for (f, uid), rows in eps.items():
            T = rows[0]['target']; rs = [r for r in rows if keep(r)]
            acc = []
            for g in groups(rs, a.merge_m):
                top = sorted(g['m'], key=lambda r: -r['score'])[:a.max_crops]
                if len(top) < 2: continue
                e = np.mean([r['emb'] for r in top], 0); e /= np.linalg.norm(e); s = temb @ e
                c = np.array([s[ix].max() for ix in idx]) / 0.01; c -= c.max(); p = np.exp(c); p /= p.sum()
                if p[E.CLASSES.index(T)] < a.theta: continue
                gt = C.Counter((r['gt_id'], r['gt']) for r in g['m']).most_common(1)[0][0]
                acc.append((min(r['step'] for r in g['m']), gt))
            acc.sort(key=lambda x: x[0])
            k = 'none' if not acc else ('ok' if acc[0][1][1] == T else 'wrong')
            res[k] += 1; byT[T][k] += 1
            res['goal'] += bool(acc and acc[0][1][0] in gids.get(uid, set()))
        print('%s %s | %s' % (name, dict(res), ' '.join('%s %s' % (t, dict(v)) for t, v in sorted(byT.items()))))


if __name__ == '__main__':
    main()
