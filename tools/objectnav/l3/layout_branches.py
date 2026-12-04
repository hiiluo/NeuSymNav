#!/usr/bin/env python3
"""L2 of the L3 layout plan: extract portals / branches from the runtime map and check them against GT exits
(EVALUATOR-ONLY, offline; docs/objectnav/L3-layout-plan.md, journal L3-sequential 03/12 pre-registration "L2").

At every transit decision (robot in a GT room of another type, before first entering T; every --every steps) of the
replayed nsadj episodes (explore_replay.Ctx), each frontier f gets
  GT label  : GT region at the point 0.6 m beyond f towards the unknown cells within 1 m (else at f); f is a GT exit when
              that region differs from the robot's GT region and is not None;
  runtime   : whether f lies behind a portal, and which portal, by
    BN    first wide -> narrow point (clearance to obstacles <= 0.5 m after >= 0.65 m) on the planner path robot -> f,
          skipping a narrow stretch at the start (robot in a corridor);
    RC    first path point whose HOV-SG room (room_of 0.5 m) differs from the robot's room (0 included);
    BN+RC the earlier of the two;
    OLD   room_of(frontier, 1.0) != robot's room, branch = that room (Stay / transit_replay).
Portals within 1 m are merged; frontiers behind one portal form a branch.
A decision is right when recall >= 0.8 and precision >= 0.8 of "behind a portal" vs GT exit, and branch purity >= 0.8.

  PYTHONPATH=src .venv/bin/python -I tools/objectnav/l3/layout_branches.py --run runs/objectnav/l3-nsadj-dev40 \
      --emb runs/objectnav/l3-rerender/l3-nsadj-dev40 --gt runs/objectnav/l3-p2b-gt --split dev \
      --out runs/objectnav/l3-layout/L2_BRANCHES.txt
"""
import argparse, collections as C, gzip, json, math, os, sys
from pathlib import Path

import numpy as np
from scipy import ndimage

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from explore_replay import Ctx, WALL_W  # noqa: E402
from p2b_eval import cells_of, locate  # noqa: E402
from neusymnav.objectnav.l3.room_type_v3 import RoomTypeV3  # noqa: E402
from neusymnav.objectnav.l3.room_scope import room_types  # noqa: E402
from neusymnav.objectnav.l3.in_room import room_of  # noqa: E402
from neusymnav.objectnav.paper.planner import DistanceField, wall_penalty  # noqa: E402

LEVEL_DZ = 1.0
NARROW_M, WIDE_M = 0.5, 0.65
MERGE_M = 1.0
BEYOND_M = 0.6
METHODS = ('BN', 'RC', 'BN+RC', 'OLD')


def portal_bn(path, clr, res):
    """First wide -> narrow point on the path (cell), skipping a narrow start."""
    seen_wide = False
    for cell in path:
        c = clr[cell] * res
        if c >= WIDE_M:
            seen_wide = True
        elif c <= NARROW_M and seen_wide:
            return cell
    return None


def portal_rc(path, m, rooms, cur):
    if not cur:
        return None
    for cell in path:
        if room_of(rooms, m.xy(cell), 0.5) != cur:
            return cell
    return None


def merge(points, res):
    """points: list of cell or None -> branch ids (None stays None), merging within MERGE_M."""
    reps, ids = [], []
    for p in points:
        if p is None:
            ids.append(None); continue
        for k, q in enumerate(reps):
            if math.hypot(p[0] - q[0], p[1] - q[1]) * res <= MERGE_M:
                ids.append(k); break
        else:
            reps.append(p); ids.append(len(reps) - 1)
    return ids


def judge(marked, branch, exit_gt, label):
    tp = sum(m and e for m, e in zip(marked, exit_gt)); ne = sum(exit_gt); nm = sum(marked)
    rec = tp / ne if ne else 1.0; prec = tp / nm if nm else 0.0
    groups = C.defaultdict(list)
    for b, l, m in zip(branch, label, marked):
        if m: groups[b].append(l)
    tot = sum(len(v) for v in groups.values())
    pur = sum(C.Counter(v).most_common(1)[0][1] for v in groups.values()) / tot if tot else 0.0
    return rec, prec, pur, (rec >= 0.8 and prec >= 0.8 and pur >= 0.8), any(m and e for m, e in zip(marked, exit_gt))


def main():
    ap = argparse.ArgumentParser()
    for k in ('run', 'emb', 'gt', 'split', 'out'):
        ap.add_argument('--' + k, required=True)
    ap.add_argument('--every', type=int, default=10)
    a = ap.parse_args()
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
    from neusymnav.objectnav.langmap_episodes import load_langmap_set
    eps = {e.uid: e for e in load_langmap_set('langmap_room', a.split, Path(DEFAULT_HABITAT_DATA))}
    md = Path('local-assets/models/b3/siglip2-base-patch16-224')
    texts = json.loads((md / 'texts.json').read_text()); temb = np.load(md / 'text.npy').astype(np.float32)
    text = {t: temb[i] for i, t in enumerate(texts)}
    kbp = 'configs/objectnav/kb/nssearch-kb-v2.json'; kb = json.loads(Path(kbp).read_text())
    clf = RoomTypeV3.load(kbp, 'configs/taxonomy-v1.json', 'configs/objectnav/l3/room-alias-v1.json')
    run = Path(a.run); gts = {}
    dump = []; pool = C.Counter(); pur = C.defaultdict(list)
    res = {k: [] for k in METHODS}; nskip = 0; nbranch = {k: [] for k in METHODS}
    for line in open(run / 'trajectories.jsonl'):
        rec = json.loads(line); u = rec['uid']; ep = eps.get(u)
        tag = u.replace('/', '_').replace('#', '_')
        ev, em = run / 'evidence' / (tag + '.jsonl.gz'), Path(a.emb) / (tag + '.npz')
        types = sorted(room_types(getattr(ep, 'room_name', '') or '')) if ep else []
        if ep is None or not ev.exists() or not em.exists() or not types:
            continue
        z = np.load(em); embs = {int(s): e for s, e in zip(z['step'], z['emb'])}
        frames = [json.loads(l) for l in gzip.open(ev)]
        sf = next(x for x in os.listdir(a.gt) if x.endswith(ep.scene_short + '.json.gz'))
        gt = gts.setdefault(sf, json.load(gzip.open(os.path.join(a.gt, sf))))
        T = {gt['region_of'][o] for o in ep.target_object_ids if o in gt['region_of']}
        z0 = rec['positions'][0][1]
        owner = {c: rid for rid, r in gt['regions'].items() if r.get('grid') and abs(float(r['floor_z']) - z0) < LEVEL_DZ
                 for c in cells_of(r['grid'])[1]}
        ctx = Ctx(rec, frames, embs, text, types, clf, kb)
        entered = False
        for i in range(len(frames)):
            s, xy = ctx.step(i)
            g_robot = locate(xy, owner, 0.3)
            entered = entered or g_robot in T
            if i % a.every or i < 5 or entered or g_robot is None:
                continue
            if set(room_types(gt['regions'][g_robot]['label'])) & set(types):
                continue
            m = ctx.map
            trav = m.traversable(xy)
            fr = m.frontiers(trav, min_cells=3)
            if len(fr) < 2:
                continue
            field = DistanceField(trav, m.cell(xy), penalty=wall_penalty(m.level.obstacle, m.res, 0.5, WALL_W))
            paths = [field.path(f.cell) for f in fr]
            keep = [bool(p) for p in paths]
            if sum(keep) < 2:
                continue
            fr = [f for f, k_ in zip(fr, keep) if k_]; paths = [p for p in paths if p]
            unknown = ~m.level.explored
            labels, exit_gt, labels2 = [], [], []
            for f in fr:
                r0, c0 = f.cell; k = int(round(1.0 / m.res))
                win = unknown[max(0, r0 - k):r0 + k + 1, max(0, c0 - k):c0 + k + 1]
                rr, cc = np.nonzero(win)
                pt = f.xy
                if len(rr):
                    tgt = m.xy((int(rr.mean()) + max(0, r0 - k), int(cc.mean()) + max(0, c0 - k)))
                    v = np.array(tgt) - np.array(f.xy); n = np.linalg.norm(v)
                    if n > 1e-6: pt = tuple(np.array(f.xy) + BEYOND_M * v / n)
                g = locate(pt, owner, 0.3)
                if g is None: g = locate(f.xy, owner, 0.3)
                labels.append(g); exit_gt.append(g is not None and g != g_robot)
                seq = [locate(m.xy(c), owner, 0.3) for c in paths[len(labels) - 1]] + [locate(pt, owner, 0.3)]
                fx = next((x for x in seq if x is not None and x != g_robot), None)
                labels2.append(fx if fx is not None else (g_robot if any(x == g_robot for x in seq) else None))
            if not any(exit_gt):
                nskip += 1; continue
            clr = ndimage.distance_transform_edt(~m.level.obstacle)
            cur = room_of(ctx.rooms, xy, 0.5) if ctx.rooms.origin is not None else 0
            bn = [portal_bn(p, clr, m.res) for p in paths]
            rc = [portal_rc(p, m, ctx.rooms, cur) if ctx.rooms.origin is not None else None for p in paths]
            both = []
            for p, x, y in zip(paths, bn, rc):
                idx = {c: j for j, c in enumerate(p)}
                cand = [c for c in (x, y) if c is not None]
                both.append(min(cand, key=lambda c: idx[c]) if cand else None)
            ex2 = [l is not None and l != g_robot for l in labels2]
            for meth, pts in (('BN+RC', both),):
                br = merge(pts, m.res)
                for b, l, e in zip(br, labels2, ex2):
                    if l is None: continue
                    pool['tp'] += (b is not None) and e; pool['fp'] += (b is not None) and not e; pool['fn'] += (b is None) and e
                    if b is not None: pur[(len(dump), b)].append(l)
            dump.append(dict(labels2=labels2, uid=u.split('dev/')[-1], step=s, n=len(fr), exit_gt=exit_gt, labels=labels, g_robot=g_robot,
                             own=[locate(f.xy, owner, 0.3) for f in fr], size=[f.size for f in fr],
                             dist=[len(p) * m.res for p in paths], bnrc=[None if b is None else list(b) for b in both],
                             bn=[None if b is None else list(b) for b in bn], rc=[None if b is None else list(b) for b in rc]))
            old_b = [room_of(ctx.rooms, f.xy, 1.0) if ctx.rooms.origin is not None else 0 for f in fr]
            for meth, pts in (('BN', bn), ('RC', rc), ('BN+RC', both)):
                br = merge(pts, m.res); marked = [b is not None for b in br]
                res[meth].append(judge(marked, br, exit_gt, labels)); nbranch[meth].append(len({b for b in br if b is not None}))
            marked = [bool(cur) and b != cur for b in old_b]
            res['OLD'].append(judge(marked, old_b, exit_gt, labels)); nbranch['OLD'].append(len({b for b, mk in zip(old_b, marked) if mk}))
        print('%s done (%d decisions)' % (u, len(res['BN'])), flush=True)
    L = ['L2 branch extraction (evaluator-only), run %s, every %d steps; transit decisions with a GT exit: %d (skipped without: %d)'
         % (run.name, a.every, len(res['BN']), nskip)]
    for meth in METHODS:
        x = np.array([r[:4] for r in res[meth]], float); any_hit = np.mean([r[4] for r in res[meth]])
        L.append('  %-6s right %.3f | recall %.2f precision %.2f purity %.2f (means) | some marked frontier is a GT exit %.2f | '
                 'branches per decision %.2f' % (meth, x[:, 3].mean(), x[:, 0].mean(), x[:, 1].mean(), x[:, 2].mean(), any_hit,
                                                 np.mean(nbranch[meth])))
    best = max(('BN', 'RC', 'BN+RC'), key=lambda k: np.mean([r[3] for r in res[k]]))
    rate = np.mean([r[3] for r in res[best]])
    L.append('GATE L2: best of {BN, RC, BN+RC} = %s, right %.3f (>= 0.80) -> %s' % (best, rate, 'PASS' if rate >= 0.8 else 'FAIL'))
    with open(str(a.out).replace('.txt', '.jsonl'), 'w') as fh:
        for d_ in dump: fh.write(json.dumps(d_, default=lambda o: o.item() if hasattr(o, 'item') else str(o)) + '\n')
    P = pool['tp'] / max(pool['tp'] + pool['fp'], 1); R = pool['tp'] / max(pool['tp'] + pool['fn'], 1)
    tot = sum(len(v) for v in pur.values()); PU = sum(C.Counter(v).most_common(1)[0][1] for v in pur.values()) / max(tot, 1)
    L.append('FIX (label = first GT exit on the path, None dropped), BN+RC pooled: precision %.3f recall %.3f purity %.3f '
             '(%d frontiers, %d branches) -> GATE L2 fix %s' % (P, R, PU, sum(pool.values()), len(pur),
                                                              'PASS' if min(P, R, PU) >= 0.8 else 'FAIL (stop the direction)'))
    txt = '\n'.join(L); print(txt)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True); Path(a.out).write_text(txt + '\n')


if __name__ == '__main__':
    main()
