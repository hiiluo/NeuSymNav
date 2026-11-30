#!/usr/bin/env python3
"""Oracle study: do the anchors named in the InstanceNav text single out the goal? (EVALUATOR-ONLY)

For every episode goal, the anchors are the taxonomy-v1 labels (names + aliases) found in the PSL
extrinsic text, minus the goal category's own detector labels. With ground-truth boxes
(hm3d_instances.py) and perfect perception, ``near(anchor, r)`` keeps an instance of the goal category
when some instance of the anchor label lies within ``r`` m of its floor-plan box at a compatible height.
Reported per radius: share of goals kept (recall of the predicate), mean share of same-category
distractors kept, and the chance of picking the goal uniformly among the kept instances versus 1/n.
This bounds what the ``near`` predicate can do; it chooses nothing at runtime.

    PYTHONPATH=src .venv/bin/python tools/objectnav/instance/anchor_study.py --out runs/objectnav/l2-anchor-study
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from hm3d_instances import instance_boxes  # noqa: E402
from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA, load_episode_set  # noqa: E402
from neusymnav.objectnav.skill.text_parse import anchor_labels, anchors_in, vocabulary as tax_vocabulary  # noqa: E402

RADII = (0.5, 1.0, 1.5, 2.0)
BELOW_M, ABOVE_M = 0.3, 1.5          # anchor height window around the goal box (e.g. a painting above a sofa)
MODES = ('all', 'any', 'count')


def vocabulary():
    names = dict(tax_vocabulary())
    cats = json.loads((ROOT / 'configs/objectnav/goal-categories-v1.json').read_text())['hm3d']
    return names, cats


def hm3d_label(raw, names):
    """Raw HM3D instance name -> taxonomy label (exact name/alias, else its last word(s))."""
    raw = raw.lower().strip()
    words = raw.split()
    for k in range(len(words)):
        tail = ' '.join(words[k:])
        for cand in (tail, tail[:-1] if tail.endswith('s') else None):
            if cand and cand in names:
                return names[cand]
    return None


def _gap(lo_a, hi_a, lo_b, hi_b):
    """Floor-plan distance between two boxes (x, z of the y-up frame); 0 when they overlap."""
    dx = max(0.0, lo_b[0] - hi_a[0], lo_a[0] - hi_b[0])
    dz = max(0.0, lo_b[2] - hi_a[2], lo_a[2] - hi_b[2])
    return float(np.hypot(dx, dz))


def _height_ok(goal, other):
    return other['max'][1] >= goal['min'][1] - BELOW_M and other['min'][1] <= goal['max'][1] + ABOVE_M


def anchor_distance(box, anchor, by_label):
    ds = [_gap(box['min'], box['max'], o['min'], o['max'])
          for lab in anchor_labels(anchor) for o in by_label.get(lab, []) if _height_ok(box, o)]
    return min(ds) if ds else float('inf')


def study(episodes, objectnav, habitat_data, names, cats, cache_dir):
    same_cat = defaultdict(set)                            # (scene, category) -> instance ids (ObjectNav goals)
    for e in objectnav:
        same_cat[(e.scene_short, e.object_category)].update(g.object_id for g in e.goals)
    rows, seen = [], set()
    for scene in sorted({e.scene_short for e in episodes}):
        eps = [e for e in episodes if e.scene_short == scene]
        cache = cache_dir / ('%s.boxes.json' % scene)
        if cache.is_file():
            boxes = {int(k): v for k, v in json.loads(cache.read_text()).items()}
            if any(b.get('frame') != 'habitat_y_up' for b in boxes.values()):
                raise SystemExit('%s: boxes in the glb frame (before the 29/11 fix); use a new --out' % cache)
        else:
            boxes = instance_boxes(Path(eps[0].scene_path.replace('.basis.glb', '.semantic.glb')))
            cache.write_text(json.dumps(boxes))
        by_label = defaultdict(list)
        for oid, b in boxes.items():
            lab = hm3d_label(b['name'], names)
            if lab is not None:
                by_label[lab].append(dict(b, id=oid))
        for e in eps:
            if e.goal_key in seen:
                continue                                    # one row per goal instance
            seen.add(e.goal_key)
            gid = e.goals[0].object_id
            pool = sorted(same_cat[(scene, e.object_category)] | {gid})
            anchors = anchors_in(e.extrinsic, cats[e.object_category])
            dist = {}
            for oid in pool:
                if oid not in boxes:
                    continue
                dist[oid] = {a: anchor_distance(boxes[oid], a, {k: [o for o in v if o['id'] != oid]
                                                                   for k, v in by_label.items()}) for a in anchors}
            if gid not in dist:
                continue
            rows.append(dict(goal=e.goal_key, scene=scene, category=e.object_category, anchors=anchors,
                             n=len(dist), goal_d=dist[gid],
                             distractor_d=[d for oid, d in dist.items() if oid != gid],
                             goal_id=gid, distractor_ids=[oid for oid in dist if oid != gid]))
    return rows


def _score(d, r, mode):
    near = [v <= r for v in d.values()]
    if mode == 'all':
        return float(all(near))
    if mode == 'any':
        return float(any(near))
    return float(sum(near))


def summarize(rows, radii=RADII):
    """P(pick goal): pick uniformly among the instances with the best score (all: AND filter, any: OR
    filter, count: most named anchors near); with no instance scoring above 0 the pick falls back to
    uniform over all instances, as a policy that ignores the text would."""
    out = {}
    used = [row for row in rows if row['anchors']]
    for r in radii:
        res = dict(goals=len(used), p_pick_naive=round(float(np.mean([1.0 / row['n'] for row in used])), 3))
        for mode in MODES:
            p, kept_goal, kept_d = [], [], []
            for row in used:
                g = _score(row['goal_d'], r, mode)
                ds = [_score(d, r, mode) for d in row['distractor_d']]
                best = max([g] + ds)
                if best <= 0:
                    p.append(1.0 / row['n'])
                else:
                    p.append((g == best) / (1 + sum(x == best for x in ds)))
                kept_goal.append(g >= best and best > 0)
                if ds:
                    kept_d.append(sum(x == best and best > 0 for x in ds) / len(ds))
            res[mode] = dict(p_pick=round(float(np.mean(p)), 3), goal_top=round(float(np.mean(kept_goal)), 3),
                             distractors_top=round(float(np.mean(kept_d)), 3))
        out[str(r)] = res
    per_anchor = defaultdict(lambda: [0, 0])
    for row in rows:
        for a, d in row['goal_d'].items():
            per_anchor[a][0] += 1
            per_anchor[a][1] += d <= 1.0
    top = sorted(per_anchor.items(), key=lambda kv: -kv[1][0])[:20]
    return dict(by_radius=out, anchor_near_goal_at_1m={a: dict(named=n, near=k, share=round(k / n, 2)) for a, (n, k) in top},
                no_anchor=sum(not r['anchors'] for r in rows), rows=len(rows))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--habitat-data', type=Path, default=DEFAULT_HABITAT_DATA)
    ap.add_argument('--out', type=Path, required=True)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / 'boxes').mkdir(exist_ok=True)
    names, cats = vocabulary()
    episodes = load_episode_set('iin_text', 'val', a.habitat_data)
    dev = set(json.loads((ROOT / 'configs/objectnav/splits/iin_text-val-dev.json').read_text())['dev_scenes'])
    rows = study(episodes, load_episode_set('hm3d_v2', 'val', a.habitat_data), a.habitat_data, names, cats,
                 a.out / 'boxes')
    (a.out / 'rows.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows))
    report = dict(dev=summarize([r for r in rows if r['scene'] in dev]),
                  test=summarize([r for r in rows if r['scene'] not in dev]))
    (a.out / 'summary.json').write_text(json.dumps(report, indent=1) + '\n')
    for part in ('dev', 'test'):
        s = report[part]
        print('== %s: %d goals, %d without anchors' % (part, s['rows'], s['no_anchor']))
        for r, v in s['by_radius'].items():
            print('  r=%sm  naive %.3f  ' % (r, v['p_pick_naive']) + '  '.join(
                '%s: P %.3f goal-top %.3f distr-top %.3f' % (m, v[m]['p_pick'], v[m]['goal_top'], v[m]['distractors_top'])
                for m in MODES))
    print('per anchor, share of goals with it within 1 m (dev+test):')
    both = summarize(rows)['anchor_near_goal_at_1m']
    print('  ' + ', '.join('%s %d/%d' % (k, v['near'], v['named']) for k, v in both.items()))


if __name__ == '__main__':
    main()
