#!/usr/bin/env python3
"""Does anchor-guided exploration have a signal? (EVALUATOR-ONLY, offline on a finished find run)

    .venv/bin/python tools/objectnav/instance/anchor_explore_study.py runs/objectnav/<find run> [--out x.json]

For every episode, from the policy record (robot detections only) and the goal view points (GT, offline):
  goal_cand     a target-category memory candidate has its centroid within --cand-m of a goal view point
  anchors       detected objects carrying a label of the spec's anchors (context objects and goal-category
                candidates of an anchor category), with their floor-plan distance to the goal view points
  near_goal     some detected anchor lies within --near-m of the goal; its first frame vs the STOP step
  precision     fraction of the detected anchor objects that lie within --near-m of the goal
Map (x, y) = habitat (x, -z). Reported per L2 outcome (l2_compare.py rule), focused on the episodes
where the goal never became a candidate (the case anchor-guided exploration is meant to fix).
"""
import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'tools/objectnav/instance'))

import l2_compare as l2  # noqa: E402


def _box_dist(box_xy, vps):
    x0, y0, x1, y1 = box_xy
    best = float('inf')
    for v in vps:
        px, py = v[0], -v[2]
        dx = max(0.0, x0 - px, px - x1)
        dy = max(0.0, y0 - py, py - y1)
        best = min(best, math.hypot(dx, dy))
    return best


def study(run: Path, near_m: float, cand_m: float):
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
    from neusymnav.objectnav.skill.text_parse import anchor_labels
    trajs = l2._jsonl(run / 'trajectories.jsonl')
    info = l2.episode_info(sorted(trajs), DEFAULT_HABITAT_DATA)
    rows = l2.run_rows(run, info, 1.0, 0.5)
    out = []
    for u, t in sorted(trajs.items()):
        pol = t['diagnostics']['policy']
        f = pol.get('find') or {}
        rels = (f.get('spec') or {}).get('relations') or []
        vps = info[u]['goal_vps']
        cat = info[u]['category']
        cands = pol.get('candidates') or []
        goal_cand = any(c['views'].get(cat) and min(math.hypot(c['centroid_xy'][0] - v[0], c['centroid_xy'][1] + v[2])
                                                    for v in vps) <= cand_m for c in cands)
        labels = set()
        for r in rels:
            labels |= set(anchor_labels(r['anchor']))
        anchors = []
        for o in f.get('context_objects') or []:
            if o['label'] in labels:
                b = o['box']
                anchors.append(dict(label=o['label'], d=_box_dist((b[0], b[1], b[3], b[4]), vps), first=o['first_frame']))
        for c in cands:                                       # goal-category anchors (e.g. sofa for a tv)
            for k in c['views']:
                if k != cat and k in labels:
                    x, y = c['centroid_xy']
                    anchors.append(dict(label=k, d=_box_dist((x, y, x, y), vps), first=c['first_frame']))
        stop_step = t['steps']
        near = [a for a in anchors if a['d'] <= near_m]
        out.append(dict(uid=u, outcome=rows[u]['outcome'], n_rel=len(rels), goal_cand=goal_cand,
                        anchors=len(anchors), near=len(near),
                        near_before_end=any(a['first'] < stop_step for a in near),
                        first_near=min((a['first'] for a in near), default=None), steps=stop_step,
                        precision=None if not anchors else len(near) / len(anchors)))
    return out


def report(rows, near_m):
    def block(name, rs):
        if not rs:
            return '%-34s n=0' % name
        n = len(rs)
        has = sum(r['anchors'] > 0 for r in rs)
        near = sum(r['near'] > 0 for r in rs)
        prec = [r['precision'] for r in rs if r['precision'] is not None]
        return ('%-34s n=%3d  any anchor seen %3d  anchor within %.1f m of goal seen %3d (%.0f%%)  '
                'median precision %.2f' % (name, n, has, near_m, near, 100 * near / n,
                                           sorted(prec)[len(prec) // 2] if prec else float('nan')))
    lines = [block('all', rows)]
    for o in l2.OUTCOMES:
        lines.append(block(o, [r for r in rows if r['outcome'] == o]))
    fail = [r for r in rows if r['outcome'] not in ('ok', 'near_ok')]
    lines.append(block('failures, goal never a candidate', [r for r in fail if not r['goal_cand']]))
    lines.append(block('failures, goal was a candidate', [r for r in fail if r['goal_cand']]))
    lines.append(block('ok/near_ok', [r for r in rows if r['outcome'] in ('ok', 'near_ok')]))
    lines.append(block('rel > 0, goal never cand, failure', [r for r in fail if not r['goal_cand'] and r['n_rel']]))
    return '\n'.join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('run', type=Path)
    ap.add_argument('--near-m', type=float, default=2.0)
    ap.add_argument('--cand-m', type=float, default=1.5)
    ap.add_argument('--out', type=Path)
    a = ap.parse_args(argv)
    rows = study(a.run, a.near_m, a.cand_m)
    text = report(rows, a.near_m)
    print(text)
    if a.out:
        a.out.write_text(json.dumps(dict(run=str(a.run), near_m=a.near_m, cand_m=a.cand_m, rows=rows), indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
