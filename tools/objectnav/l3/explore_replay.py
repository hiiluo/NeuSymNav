"""Offline replay of frontier choices for room-directed exploration (EVALUATOR-ONLY; journal L3-sequential 01/12).

Rebuilds, step by step from a run's recorded evidence (subsampled depth + pose per step), the paper obstacle map, its
frontiers, the B3 target value map and per-room-type value maps (SigLIP2 embeddings from rerender_embed.py), the
S1k3 rooms, and the objects seen so far (trajectory diagnostics, by first frame). Every --every steps it asks each
exploration rule which frontier it would pick and scores the pick against the GT target regions (regions holding the
episode's target objects; evaluator-only): distance from the frontier to the nearest target cell, and regret = that
distance minus the best frontier's. One-step proxy only (B4 lesson: a better pick here is necessary, not sufficient).

  PYTHONPATH=src .venv/bin/python tools/objectnav/l3/explore_replay.py --run runs/objectnav/l3-l3b3-dev40 \
      --emb runs/objectnav/l3-rerender/l3-l3b3-dev40 --gt runs/objectnav/l3-p2b-gt --split dev --out <txt>
"""
import argparse, collections as C, gzip, json, math, os, sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from p2b_eval import cells_of  # noqa: E402
from neusymnav.objectnav.paper.obstacle_map import ObstacleMap  # noqa: E402
from neusymnav.objectnav.paper.b3.value_map import ValueMap  # noqa: E402
from neusymnav.objectnav.paper.b4.rooms import IncrementalRooms, RoomSegConfig  # noqa: E402
from neusymnav.objectnav.l3.room_type_v3 import RoomTypeV3  # noqa: E402
from neusymnav.objectnav.l3.room_explore import RoomExplore  # noqa: E402
from neusymnav.objectnav.l3.room_scope import room_types  # noqa: E402
from neusymnav.objectnav.l3.in_room import room_of  # noqa: E402
from neusymnav.objectnav.paper.planner import DistanceField, wall_penalty  # noqa: E402
from neusymnav.objectnav.paper.context_prior import ContextPrior  # noqa: E402

STRIDE, OFF = 20, 10
RES = 0.1                        # replay map resolution (the 24 x 32 depth is too sparse for 0.05 m)
TAU = 100.0                      # softmax scale over the room prompts (CLIP convention), pre-registered
WALL_W = 4.0                     # paper nav wall_weight default
CTX_CFG = json.loads(Path('configs/objectnav/find-l3b-v3.json').read_text())['context_prior']
PROMPT = dict(chair='a chair', sofa='a sofa', bed='a bed', toilet='a toilet', tv_monitor='a television', plant='a potted plant')
LABEL_OF = dict(tv_monitor='television')


def obs_of(fr):
    d = np.asarray(fr['depth_small_cm'], np.float64) / 100.0
    K = np.asarray(fr['K'], np.float64).copy()
    K[0, 0] /= STRIDE; K[1, 1] /= STRIDE; K[0, 2] = (K[0, 2] - OFF) / STRIDE; K[1, 2] = (K[1, 2] - OFF) / STRIDE
    return SimpleNamespace(depth_m=d, valid_depth=d > 0, K=K, T_world_camera=np.asarray(fr['T_world_camera'], np.float64))


class Ctx:
    """Per-episode replay state."""
    def __init__(self, rec, frames, embs, text, types, clf, kb):
        P = np.asarray(rec['positions'])
        self.xy = [(p[0], -p[2]) for p in P]; self.z = [p[1] for p in P]
        self.frames, self.embs = frames, embs
        self.map = ObstacleMap(origin_xy=self.xy[0], size_m=60.0, resolution_m=RES, stride=1, ray_stride=1)
        self.vm_target = ValueMap(79.0); self.vm_room = ValueMap(79.0); self.vm_adj = ValueMap(79.0)
        self.ctx_cfg = CTX_CFG
        self.rooms = IncrementalRooms(RoomSegConfig(high_min_bins=3))
        self.text, self.types, self.clf = text, types, clf
        pol = rec['diagnostics']['policy']; f = pol.get('find') or {}
        self.objs = [(o['first_frame'], o['label'], ((o['box'][0] + o['box'][3]) / 2, (o['box'][1] + o['box'][4]) / 2))
                     for o in f.get('context_objects', [])]
        for c in pol.get('candidates', []):
            top = max(c['views'].values(), default=0)
            for cat, v in c['views'].items():
                if v: self.objs.append((c['first_frame'], LABEL_OF.get(cat, cat), tuple(c['centroid_xy'])))
        self.target = pol['target']
        self.room_prompts = [kb['room_prompts'][t] for t in clf.types]
        self.scope = [clf.types.index(t) for t in types]
        self.rx = RoomExplore(types, clf, kb['adjacency'], weight_m=4.0, unknown_k=3.0, unknown_radius_m=1.5)
        A = np.array([[float(kb['adjacency'][x][y]) for y in clf.types] for x in clf.types]); A = A / A.sum(1, keepdims=True)
        self.adj_T = A[:, self.scope].sum(1)                     # P(next room in scope | room type), KB adjacency (BRM-style)
        self.ctx = ContextPrior(CTX_CFG, self.target)
        self.recent = []
        self.ctx_added = set()

    def step(self, i):
        fr = self.frames[i]; s = fr['step']; o = obs_of(fr)
        base = self.z[min(s, len(self.z) - 1)]; xy = self.xy[min(s, len(self.xy) - 1)]
        T = o.T_world_camera; yaw = math.atan2(T[1, 2], T[0, 2])
        self.map._select_level(base)
        self.map.update(o, robot_xy=xy, base_z_m=base)
        e = self.embs.get(s)
        if e is not None:
            e = e.astype(np.float32)
            self.vm_target.update(self.map, xy, yaw, float(e @ self.text[PROMPT[self.target]]))
            logits = TAU * np.array([e @ self.text[p] for p in self.room_prompts])
            p = np.exp(logits - logits.max()); p /= p.sum()
            self.recent.append((xy, p))
            self.vm_room.update(self.map, xy, yaw, float(p[self.scope].sum()))
            pin = float(p[self.scope].sum())
            self.vm_adj.update(self.map, xy, yaw, pin + 0.5 * float(p @ self.adj_T) * (1 - pin))
        self.rooms.add_depth(o.depth_m, o.valid_depth, np.asarray(fr['K'], np.float64), T, base, STRIDE, OFF, OFF)
        if (i + 1) % 5 == 0:
            self.rooms.segment()
        return s, xy

    def update_ctx(self, s, ctx_objs):
        for k, (f, lab, xy, z, best) in enumerate(ctx_objs):
            if f <= s and k not in self.ctx_added:
                self.ctx_added.add(k); self.ctx.add(lab, best, np.array([[xy[0], xy[1], z]]), z)

    def current_room_decision(self, s, xy, beta=0.5):
        """NS decision (A / D / R, best over scope types) of the robot's current room: v3 on the objects of that room +
        beta * log(8 q), q = mean room probabilities of the last 10 views taken inside that room. None: no room."""
        if self.rooms.origin is None:
            return None, 0
        rid = room_of(self.rooms, xy, 0.5)
        if not rid:
            return None, 0
        objs = [dict(name=n, center=c) for f, n, c in self.objs if f <= s and room_of(self.rooms, c, 0.5) == rid]
        from neusymnav.objectnav.l3.in_room import room_shape
        out = self.clf.score(objs, room_shape(self.rooms, rid))
        views = [p for v, p in self.recent[-60:] if room_of(self.rooms, v, 0.5) == rid][-10:]
        q = np.mean(views, 0) if views else None
        best = 'R'
        for t in [self.clf.types[i] for i in self.scope]:
            P = out['P'][t]
            if q is not None and t != 'hallway':
                x = math.log(P / (1 - P)) + beta * math.log(max(q[self.clf.types.index(t)], 1e-6) * len(q)); P = 1 / (1 + math.exp(-x))
            d = 'A' if P >= 0.5 else ('D' if P >= 0.1 else 'R')
            best = max(best, d, key='RDA'.index)
        return best, rid

    def room_w(self, name):
        l = self.clf.label(name)
        if not l:
            return 0.0
        return min(1.0, max(self.clf.wpos[l][i] for i in self.scope) / 2.0)

    def scene(self, s):
        objs = [(n, xy) for f, n, xy in self.objs if f <= s]
        return SimpleNamespace(all_objects=lambda: iter(('o%d' % k, n, xy) for k, (n, xy) in enumerate(objs)))


def rel(vals):
    known = [v for v in vals if v is not None]
    if len(known) < 2 or max(known) - min(known) < 0.01:
        return np.zeros(len(vals)), False
    lo, hi = min(known), max(known)
    return np.array([0.0 if v is None else (v - lo) / (hi - lo) for v in vals]), True


def main():
    ap = argparse.ArgumentParser()
    for k in ('run', 'emb', 'gt', 'split', 'out'):
        ap.add_argument('--' + k, required=True)
    ap.add_argument('--every', type=int, default=10); ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--kb', default='configs/objectnav/kb/nssearch-kb-v2.json')
    a = ap.parse_args()
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
    from neusymnav.objectnav.langmap_episodes import load_langmap_set
    eps = {e.uid: e for e in load_langmap_set('langmap_room', a.split, Path(DEFAULT_HABITAT_DATA))}
    md = Path('local-assets/models/b3/siglip2-base-patch16-224')
    texts = json.loads((md / 'texts.json').read_text()); temb = np.load(md / 'text.npy').astype(np.float32)
    text = {t: temb[i] for i, t in enumerate(texts)}
    kb = json.loads(Path(a.kb).read_text())
    clf = RoomTypeV3.load(a.kb, 'configs/taxonomy-v1.json', 'configs/objectnav/l3/room-alias-v1.json')
    run = Path(a.run); gts = {}; agg = C.defaultdict(list); flat = C.Counter(); fid = []
    lines = ['explore replay: run %s, every %d steps, map %.2f m, room softmax tau %.0f' % (run.name, a.every, RES, TAU)]
    n = 0
    for line in open(run / 'trajectories.jsonl'):
        rec = json.loads(line); ep = eps.get(rec['uid'])
        tag = rec['uid'].replace('/', '_').replace('#', '_')
        ev, em = run / 'evidence' / (tag + '.jsonl.gz'), Path(a.emb) / (tag + '.npz')
        types = sorted(room_types(getattr(ep, 'room_name', '') or '')) if ep else []
        if ep is None or not ev.exists() or not em.exists() or not types: continue
        z = np.load(em); embs = {int(s): e for s, e in zip(z['step'], z['emb'])}
        frames = [json.loads(l) for l in gzip.open(ev)]
        sf = next(x for x in os.listdir(a.gt) if x.endswith(ep.scene_short + '.json.gz'))
        gt = gts.setdefault(sf, json.load(gzip.open(os.path.join(a.gt, sf))))
        Tr = {gt['region_of'][o] for o in ep.target_object_ids if o in gt['region_of']}
        tcells = np.array([c for g in Tr if gt['regions'][g].get('grid') for c in cells_of(gt['regions'][g]['grid'])[1]], float)
        if not len(tcells): continue
        tpts = (tcells + 0.5) * 0.1
        ctx = Ctx(rec, frames, embs, text, types, clf, kb)
        tset = {(int(c[0]), int(c[1])) for c in tcells}
        entered = False                                   # goto(room) phase = before the robot first stands in a target region
        fz = rec['positions'][0][1]
        ctx_objs = [(o['first_frame'], o['label'], ((o['box'][0] + o['box'][3]) / 2, (o['box'][1] + o['box'][4]) / 2), fz, o['best'])
                    for o in (rec['diagnostics']['policy'].get('find') or {}).get('context_objects', [])]
        for i in range(len(frames)):
            s, xy = ctx.step(i)
            entered = entered or (int(math.floor(xy[0] / 0.1)), int(math.floor(xy[1] / 0.1))) in tset
            if i % a.every or i < 5: continue
            m = ctx.map
            ctx.update_ctx(s, ctx_objs)
            trav = m.traversable(xy)
            fr = m.frontiers(trav, min_cells=3)
            if len(fr) < 2: continue
            field = DistanceField(trav, m.cell(xy), penalty=wall_penalty(m.level.obstacle, m.res, 0.5, WALL_W))
            geo = np.array([field.distance(f.cell) * m.res for f in fr])
            keep = np.isfinite(geo)
            if keep.sum() < 2: continue
            fr = [f for f, k_ in zip(fr, keep) if k_]; geo = geo[keep]
            d = np.array([np.min(np.hypot(tpts[:, 0] - f.xy[0], tpts[:, 1] - f.xy[1])) for f in fr])
            cost = geo                                            # planner path cost (wall-penalised), as the runtime
            vt, okt = rel([ctx.vm_target.at(m, f.cell, 3) for f in fr])
            vr, okr = rel([ctx.vm_room.at(m, f.cell, 3) for f in fr])
            va, _ = rel([ctx.vm_adj.at(m, f.cell, 3) for f in fr])
            b3 = cost - 4.0 * vt - np.array([ctx.ctx.bonus(f.xy, ctx.z[min(s, len(ctx.z) - 1)] + 0.0) for f in fr])
            rb, tr = ctx.rx.bonus(fr, ctx.rooms, ctx.scene(s), m.level.explored, m.res)
            if tr.get('flat'):
                rids = [room_of(ctx.rooms, f.xy, 1.0) for f in fr] if ctx.rooms.origin is not None else [0] * len(fr)
                reason = 'no rooms yet' if ctx.rooms.origin is None or not any(rids) else (
                    'all frontiers in one room' if len(set(rids)) == 1 and rids[0] else
                    ('frontiers outside rooms' if all(r == 0 for r in rids) else 'rooms differ but same utility'))
                flat[reason] += 1
            else:
                flat['not flat'] += 1
            dec, cur = ctx.current_room_decision(s, xy)
            seen = [(n, c) for f_, n, c in ctx.objs if f_ <= s]
            wts = [(ctx.room_w(n), c) for n, c in seen]
            wts = [(w, c) for w, c in wts if w > 0]
            rctx = np.array([4.0 * max([w * math.exp(-math.dist(f.xy, c) / 1.5) for w, c in wts if math.dist(f.xy, c) <= 4.0] or [0.0])
                             for f in fr])

            def subgoal(raw):
                if dec == 'A':
                    return b3
                vals = np.array([v if v is not None else -1.0 for v in raw])
                known = (cost <= cost.min() + 5.0) & (vals >= 0)
                if known.sum() < 2 or np.ptp(vals[known]) < 0.05:
                    return b3
                sc = np.where(known, -vals, np.inf)
                return sc + 1e-3 * b3                          # max V inside the budget; B3 breaks ties
            rid_f = np.array([room_of(ctx.rooms, f.xy, 1.0) if ctx.rooms.origin is not None else 0 for f in fr])
            stay = np.zeros(len(fr))
            if dec == 'A':
                stay = 4.0 * (rid_f == cur)                      # in the target room: search it before leaving (HOZ / BRM)
            elif dec == 'R':
                stay = 4.0 * (rid_f != cur)                      # ruled-out room: prefer frontiers that leave it
            agg['_cur'].append(dec or 'none')
            picks = {'nearest': cost, 'B3': b3, 'H3v1': b3 - rb, 'RoomVM': b3 - 4.0 * vr, 'RoomVM8': b3 - 8.0 * vr,
                     'RoomAdj8': b3 - 8.0 * va, 'NSstay': b3 - stay, 'NSstay+RoomVM8': b3 - stay - 8.0 * vr,
                     'SubGoalVM': subgoal([ctx.vm_room.at(m, f.cell, 3) for f in fr]),
                     'SubGoalAdj': subgoal([ctx.vm_adj.at(m, f.cell, 3) for f in fr]),
                     'RoomCtx': b3 - rctx, 'RoomCtx+RoomAdj8': b3 - rctx - 8.0 * va}
            # fidelity: is the replayed B3 pick the frontier best aligned with where the robot actually went next?
            nxt = ctx.xy[min(s + a.every, len(ctx.xy) - 1)]
            mv = (nxt[0] - xy[0], nxt[1] - xy[1])
            if math.hypot(*mv) > 0.5:
                cosf = [((f.xy[0] - xy[0]) * mv[0] + (f.xy[1] - xy[1]) * mv[1]) / max(1e-6, math.hypot(f.xy[0] - xy[0], f.xy[1] - xy[1]) * math.hypot(*mv)) for f in fr]
                agg['_fid'].append((cosf[int(np.argmin(b3))], max(cosf)))
            best = d.min()
            for k, sc in picks.items():
                j = int(np.argmin(sc)); agg[k].append((d[j], d[j] - best, d[j] <= 1.0, not entered))
            agg['_flat_room_vm'].append(not okr)
        agg['_area'].append((m.explored_area_m2(), rec['diagnostics']['policy'].get('map', {}).get('explored_m2')))
        n += 1
        print('%s done (%d decisions so far)' % (rec['uid'], len(agg['B3'])), flush=True)
        if a.limit and n >= a.limit: break
    lines.append('episodes %d, decisions %d; room value map flat (spread < 0.01) at %.2f of decisions' % (
        n, len(agg['B3']), np.mean(agg['_flat_room_vm']) if agg['_flat_room_vm'] else float('nan')))
    lines.append('H3 v1 room-bonus state per decision: %s' % dict(flat))
    fa = np.array(agg['_fid'], float); ar = np.array([x for x in agg['_area'] if x[1]], float)
    if len(fa):
        lines.append('fidelity: replayed B3 pick points where the robot went (cos > 0.7) at %.2f of moving decisions (best '
                     'frontier direction cos > 0.7 at %.2f); explored area replay / runtime median %.2f' % (
                         np.mean(fa[:, 0] > 0.7), np.mean(fa[:, 1] > 0.7), np.median(ar[:, 0] / ar[:, 1]) if len(ar) else float('nan')))
    lines.append('current-room NS decision per decision: %s' % dict(C.Counter(agg['_cur'])))
    for k in ('nearest', 'B3', 'H3v1', 'RoomVM', 'RoomVM8', 'RoomAdj8', 'NSstay', 'NSstay+RoomVM8', 'SubGoalVM', 'SubGoalAdj',
              'RoomCtx', 'RoomCtx+RoomAdj8'):
        x = np.array(agg[k], float)
        pre = x[x[:, 3] > 0]
        lines.append('  %-14s goto(room) phase (n %d): mean dist %.2f m  within 1 m %.3f' % (k, len(pre), pre[:, 0].mean(), pre[:, 2].mean()))
        lines.append('  %-8s mean dist to target %.2f m  mean regret %.2f m  pick within 1 m of target %.3f' % (
            k, x[:, 0].mean(), x[:, 1].mean(), x[:, 2].mean()))
    txt = '\n'.join(lines); print(txt); Path(a.out).write_text(txt + '\n')


if __name__ == '__main__':
    main()
