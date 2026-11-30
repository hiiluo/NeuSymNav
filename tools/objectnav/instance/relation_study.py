#!/usr/bin/env python3
"""Oracle study: does spatial reasoning over a scene graph single out the InstanceNav goal? (EVALUATOR-ONLY)

Ground-truth boxes and regions (hm3d_instances.py, cached by anchor_study.py) stand in for a perfect 3-D
scene graph; the text goes through a rule-based relation parser (no model). For every goal, each instance
of its category in the scene (ObjectNav goals + the IIN goal) gets a score = number of the text's relations
it satisfies, and P(pick goal) = chance of the goal among the best-scored instances (uniform over all when
none scores > 0), as in anchor_study.py. Variants (journal L2, 29/11, gate written before the run):

  V0  near-count, 0.5 m (the runtime rule of find v1/v2)
  V1  near-count, 2.0 m
  V2  V1, the anchor counted only in the candidate's HM3D region
  V3  V2, typed relations from the parser: on / above / below replace near for their anchor
  V4  V3 + left / right / front / behind, viewpoint-aware: the most directional relations holding at once at
      one viewpoint (24 bearings x radii 0.8-2.0 m around the candidate), as Context-Nav (CVPR 2026)
  +attr  each variant + 1 * z(SigLIP crop-text similarity among the instances) from l2-attr-study

    PYTHONPATH=src .venv/bin/python tools/objectnav/instance/relation_study.py --out runs/objectnav/l2-relation-study
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
MAIN = ROOT.parents[2] if ROOT.parent.name == 'worktrees' else ROOT
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from anchor_study import _gap, _height_ok, hm3d_label, vocabulary  # noqa: E402
from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA, load_episode_set  # noqa: E402
from neusymnav.objectnav.skill.text_parse import anchor_labels, anchors_in, vocabulary as tax_vocabulary  # noqa: E402

TARGET_WORDS = {'chair': ('chair', 'armchair', 'stool', 'seat'), 'sofa': ('sofa', 'couch'), 'bed': ('bed',),
                'toilet': ('toilet',), 'tv_monitor': ('tv', 'television', 'monitor', 'screen'),
                'plant': ('plant', 'flower', 'flowers')}
SELF_WORDS = ('it', 'its', 'itself')
IMAGE_WORDS = ('picture', 'image', 'photo', 'scene', 'frame')
# relation keyword -> (relation, phrase regex)
KEYWORDS = (('above', r'\b(above|over)\b'), ('below', r'\b(below|under|underneath|beneath)\b'),
            ('on', r'\bon\s+(top\s+of\s+)?(?!(the|its|their|both|either|each)\s+(\w+\s+)?(left|right|sides?|other|wall|walls|floor|ceiling)\b)'
                   r'(?=(the|a|an|its|it|two|three|several|some)\b)'),
            ('left', r'\b(to\s+the\s+left|on\s+the\s+left|to\s+its\s+left|left\s+side|left\s+of)\b'),
            ('right', r'\b(to\s+the\s+right|on\s+the\s+right|to\s+its\s+right|right\s+side|right\s+of)\b'),
            ('behind', r'\bbehind\b'), ('front', r'\bin\s+front\s+of\b'))
DIRECTIONAL = ('left', 'right', 'front', 'behind')
NEAR_M = (0.5, 2.0)
BEARINGS, RADII = 24, (0.8, 1.2, 1.6, 2.0)
EPS_M, EPS_DEG, DIR_MAX_M = 0.15, 25.0, 3.0


# ---------------------------------------------------------------- parser
def _mentions(sentence, category, vocab, own):
    """[(start, end, kind, label)] kind: target | self | image | anchor."""
    s = sentence.lower()
    out = []
    for w in TARGET_WORDS[category]:
        out += [(m.start(), m.end(), 'target', category) for m in re.finditer(r'\b%s(e?s)?\b' % w, s)]
    out += [(m.start(), m.end(), 'self', category) for m in re.finditer(r'\b(%s)\b' % '|'.join(SELF_WORDS), s)]
    out += [(m.start(), m.end(), 'image', None) for m in re.finditer(r'\b(%s)\b' % '|'.join(IMAGE_WORDS), s)]
    for term, label in vocab:
        if label in own:
            continue
        for m in re.finditer(r'\b%s(e?s)?\b' % re.escape(term).replace(r'\ ', r'\s+'), s):
            if not any(a <= m.start() < b for a, b, _k, _l in out if _k == 'target'):
                out.append((m.start(), m.end(), 'anchor', label))
    out.sort()
    keep = []                                       # longest anchor wins ('coffee table' over 'table')
    for m in out:
        if keep and m[3] and keep[-1][3] and m[0] < keep[-1][1]:
            if m[1] - m[0] > keep[-1][1] - keep[-1][0]:
                keep[-1] = m
            continue
        keep.append(m)
    return keep


def parse_relations(text, category, own):
    """Typed relations between the target and an anchor: [(rel, anchor, role)], role 'anchor' means
    'anchor rel target' (a painting above the sofa), 'target' means 'target rel anchor' (a plant on a table).
    Directional relations are anchor-relative-to-target in the goal image frame."""
    vocab = tax_vocabulary()
    rels = []
    for sentence in re.split(r'(?<=[.;!?])\s+|\n+', text):
        ms = _mentions(sentence, category, vocab, own)
        s = sentence.lower()
        starts = sorted(k.start() for _r, p in KEYWORDS for k in re.finditer(p, s))
        clause = [m.start() for m in re.finditer(r',?\s+and\s+|;|\bwhich\b|\bwhile\b', s)]
        for rel, pat in KEYWORDS:
            for k in re.finditer(pat, s):
                stop = min([x for x in starts + clause if x > k.end() + 1] + [len(s)])
                after = [m for m in ms if m[0] >= k.end() and m[0] - k.end() <= 40]
                before = [m for m in ms if m[1] <= k.start() and k.start() - m[1] <= 60]
                obj = after[0] if after else None
                if obj is None:
                    continue
                obj_is_target = obj[2] in ('target', 'self') or (rel in DIRECTIONAL and obj[2] == 'image')
                if obj_is_target:
                    subj = [m for m in before if m[2] == 'anchor']
                    if subj:
                        rels.append((rel, subj[-1][3], 'anchor'))
                    elif k.start() < 25:            # phrase-first: "To its left are two pillows, a table ..."
                        rels += [(rel, m[3], 'anchor') for m in ms if m[2] == 'anchor' and obj[1] < m[0] < stop]
                elif obj[2] == 'anchor':
                    subj = before[-1] if before else None
                    if subj is not None and subj[2] in ('target', 'self') and rel not in DIRECTIONAL:
                        rels.append((rel, obj[3], 'target'))
    return sorted(set(rels))


# ---------------------------------------------------------------- geometry (y-up frame, floor plan x-z)
def _centre(b):
    return np.array([(b['min'][0] + b['max'][0]) / 2, (b['min'][2] + b['max'][2]) / 2])


def on_top(upper, lower):
    """``upper`` rests on ``lower``: footprints overlap and its bottom lies between the bottom (+0.15 m) and the
    top (+0.10 m) of ``lower``. Not 'bottom at lower's top': a bed's box top is its headboard (29/11 diagnosis:
    that rule held for 10 % of the goals)."""
    lo_l, hi_l = lower['min'][1], lower['max'][1]
    return _gap(upper['min'], upper['max'], lower['min'], lower['max']) <= 0.15 and \
        lo_l + 0.15 <= upper['min'][1] <= hi_l + 0.10 and upper['max'][1] > lo_l + 0.5 * (hi_l - lo_l)


def above(upper, lower):
    return _gap(upper['min'], upper['max'], lower['min'], lower['max']) <= 1.0 and upper['min'][1] >= lower['max'][1] - 0.1


def typed_ok(rel, role, cand, anchor):
    a, t = (anchor, cand) if role == 'anchor' else (cand, anchor)      # a rel t
    if rel == 'on':
        return on_top(a, t)
    if rel == 'above':
        return above(a, t)
    if rel == 'below':
        return above(t, a)
    raise ValueError(rel)


def directional_best(cand, dir_rels, by_label):
    """Most directional relations holding together at one viewpoint around the candidate."""
    if not dir_rels:
        return 0
    c = _centre(cand)
    groups = [[_centre(o) for lab in anchor_labels(a) for o in by_label.get(lab, [])
               if _gap(cand['min'], cand['max'], o['min'], o['max']) <= DIR_MAX_M] for rel, a in dir_rels]
    if not any(groups):
        return 0
    best = 0
    for k in range(BEARINGS):
        th = 2 * math.pi * k / BEARINGS
        for r in RADII:
            v = c + r * np.array([math.cos(th), math.sin(th)])
            f = (c - v) / np.linalg.norm(c - v)
            right = np.array([-f[1], f[0]])
            lat_t, dep_t = float((c - v) @ right), float((c - v) @ f)
            n = 0
            for (rel, _a), pts in zip(dir_rels, groups):
                for p in pts:
                    lat, dep = float((p - v) @ right), float((p - v) @ f)
                    if dep <= 0.05:
                        continue                      # behind the camera: not in the image
                    ang = abs(math.degrees(math.atan2(lat, dep)))
                    if (rel == 'left' and lat <= lat_t - EPS_M) or (rel == 'right' and lat >= lat_t + EPS_M) or \
                            (rel == 'front' and dep <= dep_t - EPS_M and ang <= EPS_DEG) or \
                            (rel == 'behind' and dep >= dep_t + EPS_M and ang <= EPS_DEG):
                        n += 1
                        break
            best = max(best, n)
    return best


def near_count(cand, anchors, by_label, r, region):
    n = 0
    for a in anchors:
        for lab in anchor_labels(a):
            if any(_height_ok(cand, o) and _gap(cand['min'], cand['max'], o['min'], o['max']) <= r
                   and (not region or o['region'] == cand['region']) for o in by_label.get(lab, [])):
                n += 1
                break
    return n


def scores(cand, anchors, rels, by_label):
    typed = [(rel, a, role) for rel, a, role in rels if rel not in DIRECTIONAL]
    dir_rels = sorted({(rel, a) for rel, a, _role in rels if rel in DIRECTIONAL})
    typed_anchors = {a for _r, a, _role in typed}
    v3 = near_count(cand, [a for a in anchors if a not in typed_anchors], by_label, 2.0, True)
    for rel, a, role in typed:
        v3 += any(typed_ok(rel, role, cand, o) for lab in anchor_labels(a) for o in by_label.get(lab, []))
    d = directional_best(cand, dir_rels, by_label)
    # P1, P2: post-hoc (29/11, after reading V0-V4): V0's 0.5 m near for untyped anchors, typed relations instead
    p1 = near_count(cand, [a for a in anchors if a not in typed_anchors], by_label, 0.5, False)
    for rel, a, role in typed:
        p1 += any(typed_ok(rel, role, cand, o) for lab in anchor_labels(a) for o in by_label.get(lab, []))
    return dict(V0=near_count(cand, anchors, by_label, 0.5, False), V1=near_count(cand, anchors, by_label, 2.0, False),
                V2=near_count(cand, anchors, by_label, 2.0, True), V3=v3, V4=v3 + d, P1=p1, P2=p1 + d)


def _pick(vals, goal_index=0):
    best = max(vals)
    if best <= 0 and all(v == vals[0] for v in vals):
        return 1.0 / len(vals)
    top = [i for i, v in enumerate(vals) if v >= best - 1e-9]
    return (goal_index in top) / len(top)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--boxes', type=Path, default=ROOT / 'runs/objectnav/l2-anchor-study-v2/boxes')
    ap.add_argument('--attr-rows', type=Path, default=ROOT / 'runs/objectnav/l2-attr-study-v2/rows.jsonl')
    ap.add_argument('--habitat-data', type=Path, default=DEFAULT_HABITAT_DATA)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    names, cats = vocabulary()
    dev_scenes = set(json.loads((ROOT / 'configs/objectnav/splits/iin_text-val-dev.json').read_text())['dev_scenes'])
    attr = {}
    for line in a.attr_rows.read_text().splitlines():
        r = json.loads(line)
        attr[r['goal']] = r['attr']                      # order: goal first, then distractor_ids (attribute_study.py)
    same_cat = defaultdict(set)
    for e in load_episode_set('hm3d_v2', 'val', a.habitat_data):
        same_cat[(e.scene_short, e.object_category)].update(g.object_id for g in e.goals)
    episodes = load_episode_set('iin_text', 'val', a.habitat_data)
    rows, seen, parse_stats = [], set(), Counter()
    for scene in sorted({e.scene_short for e in episodes}):
        boxes = {int(k): v for k, v in json.loads((a.boxes / ('%s.boxes.json' % scene)).read_text()).items()}
        if any(b.get('frame') != 'habitat_y_up' for b in boxes.values()):
            raise SystemExit('%s: boxes in the glb frame (before the 29/11 fix)' % scene)
        by_label_all = defaultdict(list)
        for oid, b in boxes.items():
            lab = hm3d_label(b['name'], names)
            if lab is not None:
                by_label_all[lab].append(dict(b, id=oid))
        for e in (x for x in episodes if x.scene_short == scene):
            if e.goal_key in seen:
                continue
            seen.add(e.goal_key)
            gid = e.goals[0].object_id
            own = cats[e.object_category]
            anchors = anchors_in(e.extrinsic, own)
            rels = [r for r in parse_relations(e.extrinsic, e.object_category, set(own)) if r[1] in anchors]
            for rel, _a, role in rels:
                parse_stats['%s/%s' % (rel, role)] += 1
            ids = [gid] + sorted((same_cat[(scene, e.object_category)] | {gid}) - {gid})
            ids = [i for i in ids if i in boxes]
            if not ids or ids[0] != gid:
                continue
            per = []
            for oid in ids:
                bl = {k: [o for o in v if o['id'] != oid] for k, v in by_label_all.items()}
                per.append(scores(boxes[oid], anchors, rels, bl))
            sims = attr.get(e.goal_key)
            rows.append(dict(goal=e.goal_key, scene=scene, category=e.object_category, n=len(ids), anchors=anchors,
                             relations=[list(r) for r in rels], scores=per, attr=sims if sims and len(sims) == len(ids) else None,
                             dev=scene in dev_scenes))
    (a.out / 'rows.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows))
    variants = ('V0', 'V1', 'V2', 'V3', 'V4', 'P1', 'P2')
    report = dict(parse=dict(parse_stats), goals_with_typed=sum(any(r[0] not in DIRECTIONAL for r in row['relations']) for row in rows),
                  goals_with_directional=sum(any(r[0] in DIRECTIONAL for r in row['relations']) for row in rows))
    for part, sel in (('dev', [r for r in rows if r['dev']]), ('test', [r for r in rows if not r['dev']])):
        used = [r for r in sel if r['anchors'] and r['n'] >= 2]
        withattr = [r for r in used if r['attr'] is not None]
        res = dict(goals=len(used), naive=round(float(np.mean([1 / r['n'] for r in used])), 3))
        for v in variants:
            res[v] = round(float(np.mean([_pick([s[v] for s in r['scores']]) for r in used])), 3)
        res['attr_subset'] = dict(goals=len(withattr), naive=round(float(np.mean([1 / r['n'] for r in withattr])), 3))
        for v in variants:
            ps, pz = [], []
            for r in withattr:
                k = np.array([s[v] for s in r['scores']], float)
                sim = np.array(r['attr'], float)
                z = (sim - sim.mean()) / sim.std() if sim.std() > 1e-9 else np.zeros_like(sim)
                ps.append(_pick(list(k)))
                pz.append(_pick(list(k + 1.0 * z)))
            res['attr_subset'][v] = round(float(np.mean(ps)), 3)
            res['attr_subset'][v + '+attr'] = round(float(np.mean(pz)), 3)
        # goal recall: the goal satisfies every relation the variant can check (perception perfect)
        res['goal_full_match'] = {v: round(float(np.mean([r['scores'][0][v] >= max(s[v] for s in r['scores']) for r in used])), 3)
                                  for v in variants}
        report[part] = res
    (a.out / 'summary.json').write_text(json.dumps(report, indent=1) + '\n')
    print(json.dumps(report, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
