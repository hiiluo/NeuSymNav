#!/usr/bin/env python3
"""Transit-room frontier replay (EVALUATOR-ONLY, offline; journal L3-sequential 03/12, pre-registered "phát lại phòng
trung chuyển").

Rebuilds each nsadj episode step by step (explore_replay.Ctx: obstacle map, frontiers, value maps, HOV-SG rooms, NS
current-room decision) and every --every steps asks which frontier each rule would pick:
  base      : RoomAdj8 = b3 - 8 * va (as nsadj)
  TR<W>     : base - W * [frontier outside the current HOV-SG room]  when the NS decision is R            (= Stay's R half)
  TP<W>     : same bonus when the room's accumulated view pT (every view taken inside the room) < 0.1 with >= 10 views
              and NS != A
  TRP<W>    : TR or TP
  ORACLE<W> : bonus W for frontiers whose GT region differs from the robot's GT region, only while the robot stands in a
              GT room of another type before entering T (evaluator-only upper bound of "leave the transit room")
Runtime membership "outside the current room" = room_of(rooms, frontier, 1.0) != current room (as Stay).
Evaluator side: GT region of the robot and of each frontier (p2b gt grid, nearest within 0.3 m), target regions T.

Reported:
  - transit decisions (robot in a GT room of another type, before first entering T): mean distance of the pick to T,
    regret, share of picks that leave the GT room; how often a GT exit frontier exists and how often the runtime
    membership marks at least one frontier "outside" (does the leave bonus have anything to act on?);
  - decisions inside T: share where a rule picks a frontier leaving T while base does not (false leave).
Gate (pre-registered): transit regret -20 % vs base AND false leave in T <= 2 % of decisions in T.

  PYTHONPATH=src .venv/bin/python -I tools/objectnav/l3/transit_replay.py --run runs/objectnav/l3-nsadj-dev40 \
      --emb runs/objectnav/l3-rerender/l3-nsadj-dev40 --gt runs/objectnav/l3-p2b-gt --split dev \
      --out runs/objectnav/l3-nsadj-dev40/TRANSIT_REPLAY.txt
"""
import argparse, collections as C, gzip, json, math, os, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from explore_replay import Ctx, rel, WALL_W  # noqa: E402
from p2b_eval import cells_of, locate  # noqa: E402
from neusymnav.objectnav.l3.room_type_v3 import RoomTypeV3  # noqa: E402
from neusymnav.objectnav.l3.room_scope import room_types  # noqa: E402
from neusymnav.objectnav.l3.in_room import room_of  # noqa: E402
from neusymnav.objectnav.paper.planner import DistanceField, wall_penalty  # noqa: E402

LEVEL_DZ = 1.0
WS = (4.0, 8.0)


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
    rules = ['base'] + ['%s%d' % (r, w) for r in ('TR', 'TP', 'TRP', 'ORACLE') for w in WS]
    tr = C.defaultdict(list)            # transit: rule -> (d, regret, leaves GT room)
    inT = C.Counter(); nT = 0
    cnt = C.Counter()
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
        tcells = np.array([c for g in T if gt['regions'][g].get('grid') for c in cells_of(gt['regions'][g]['grid'])[1]], float)
        if not len(tcells):
            continue
        tpts = (tcells + 0.5) * 0.1
        z0 = rec['positions'][0][1]
        owner = {c: rid for rid, r in gt['regions'].items() if r.get('grid') and abs(float(r['floor_z']) - z0) < LEVEL_DZ
                 for c in cells_of(r['grid'])[1]}
        gkind = lambda rid: None if rid is None else ('T' if rid in T else (
            'target_type' if set(room_types(gt['regions'][rid]['label'])) & set(types) else 'other_type'))
        ctx = Ctx(rec, frames, embs, text, types, clf, kb)
        entered = False
        for i in range(len(frames)):
            s, xy = ctx.step(i)
            g_robot = locate(xy, owner, 0.3)
            entered = entered or g_robot in T
            if i % a.every or i < 5:
                continue
            kind = gkind(g_robot)
            transit = (not entered) and kind == 'other_type'
            if not transit and kind != 'T':
                continue
            m = ctx.map
            trav = m.traversable(xy)
            fr = m.frontiers(trav, min_cells=3)
            if len(fr) < 2:
                continue
            field = DistanceField(trav, m.cell(xy), penalty=wall_penalty(m.level.obstacle, m.res, 0.5, WALL_W))
            geo = np.array([field.distance(f.cell) * m.res for f in fr]); keep = np.isfinite(geo)
            if keep.sum() < 2:
                continue
            fr = [f for f, k_ in zip(fr, keep) if k_]; geo = geo[keep]
            d = np.array([np.min(np.hypot(tpts[:, 0] - f.xy[0], tpts[:, 1] - f.xy[1])) for f in fr])
            vt, _ = rel([ctx.vm_target.at(m, f.cell, 3) for f in fr])
            va, _ = rel([ctx.vm_adj.at(m, f.cell, 3) for f in fr])
            b3 = geo - 4.0 * vt - np.array([ctx.ctx.bonus(f.xy, ctx.z[min(s, len(ctx.z) - 1)]) for f in fr])
            base = b3 - 8.0 * va
            dec, cur = ctx.current_room_decision(s, xy)
            rid_f = np.array([room_of(ctx.rooms, f.xy, 1.0) if ctx.rooms.origin is not None else 0 for f in fr])
            out_rt = (rid_f != cur) if cur else np.zeros(len(fr), bool)
            g_f = [locate(f.xy, owner, 0.3) for f in fr]
            leave_gt = np.array([g is not None and g != g_robot for g in g_f])
            # room-accumulated view pT
            pv = [p[ctx.scope].sum() for v, p in ctx.recent if cur and room_of(ctx.rooms, v, 0.5) == cur]
            tp = len(pv) >= 10 and float(np.mean(pv)) < 0.1 and dec != 'A'
            trig = dict(TR=dec == 'R' and bool(cur), TP=tp and bool(cur), TRP=(dec == 'R' or tp) and bool(cur))
            sc = {'base': base}
            for w in WS:
                for r in ('TR', 'TP', 'TRP'):
                    sc['%s%d' % (r, w)] = base - (w * out_rt if trig[r] else 0.0)
                sc['ORACLE%d' % w] = base - (w * leave_gt if transit else 0.0)
            best = d.min()
            if transit:
                cnt['transit'] += 1; cnt['gt_exit'] += int(leave_gt.any()); cnt['rt_outside'] += int(out_rt.any())
                cnt['rt_outside_hits_gt_exit'] += int((out_rt & leave_gt).any())
                for r in ('TR', 'TP', 'TRP'):
                    cnt['trig_' + r] += int(trig[r])
                cnt['dec_' + str(dec)] += 1
                for k_, v in sc.items():
                    j = int(np.argmin(v)); tr[k_].append((d[j], d[j] - best, bool(leave_gt[j])))
            else:
                nT += 1
                jb = int(np.argmin(base))
                for k_, v in sc.items():
                    j = int(np.argmin(v))
                    inT[k_] += int(leave_gt[j] and not leave_gt[jb])
        print('%s done (transit %d, inT %d)' % (u, cnt['transit'], nT), flush=True)
    L = ['transit replay: run %s, every %d steps (evaluator-only, one-step proxy)' % (run.name, a.every)]
    n = max(cnt['transit'], 1)
    L.append('transit decisions %d: a GT exit frontier exists %.2f; runtime marks some frontier outside the current room %.2f; '
             'a runtime-outside frontier is a GT exit %.2f' % (cnt['transit'], cnt['gt_exit'] / n, cnt['rt_outside'] / n,
                                                                cnt['rt_outside_hits_gt_exit'] / n))
    L.append('  NS decision at transit decisions: %s; trigger rate TR %.2f TP %.2f TRP %.2f' % (
        {k[4:]: v for k, v in cnt.items() if k.startswith('dec_')}, cnt['trig_TR'] / n, cnt['trig_TP'] / n, cnt['trig_TRP'] / n))
    L.append('decisions inside T: %d' % nT)
    b = np.array(tr['base'], float)
    for k_ in rules:
        x = np.array(tr[k_], float)
        L.append('  %-9s transit: dist to T %.2f m  regret %.2f m (%+.0f %% vs base)  pick leaves GT room %.2f | false leave in T %d (%.1f %%)' % (
            k_, x[:, 0].mean(), x[:, 1].mean(), 100 * (x[:, 1].mean() / max(b[:, 1].mean(), 1e-9) - 1), x[:, 2].mean(),
            inT[k_], 100 * inT[k_] / max(nT, 1)))
    txt = '\n'.join(L); print(txt); Path(a.out).write_text(txt + '\n')


if __name__ == '__main__':
    main()
