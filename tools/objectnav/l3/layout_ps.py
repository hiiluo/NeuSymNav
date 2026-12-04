#!/usr/bin/env python3
"""L3 of the L3 layout plan: calibration of the branch success probability P_S (EVALUATOR-ONLY, offline;
docs/objectnav/L3-layout-plan.md, journal L3-sequential 03/12 pre-registration "L3").

Same transit decisions and BN+RC branches as layout_branches.py (L2, fixed). Runtime estimate (no GT):
  A_b    unknown cells inside the house box (seen obstacle cells' bbox + 1 m) assigned to the nearest frontier centre,
         summed per branch, in m2;
  prior  q = mean SigLIP room probabilities of the views taken in the current HOV-SG room (else the last 10 views);
         open branch: sum_t0 q(t0) * sum_{t in scope} Ahat[t0][t] (KB v2 adjacency, row-normalised); here: sum_scope q;
  LR_v   mean view pT of the views with the portal within +-39.5 deg and 1-5 m, / (|scope| / 8), clipped [0.25, 4];
  LR_o   product over KB-labelled objects seen, nearest frontier in b, not in the current room, of
         P(l | scope) / mean_t P(l | t), clipped [0.25, 4];
  P_S(b) ~ A_b * prior * LR_v * LR_o over all branches (here included). No exclusion term (not implemented in L3).
GT: branch b positive when T is reachable in the GT room graph from b's majority first GT exit without passing the
robot's GT region. Gate: pooled AUC >= 0.70 and Brier(full) < Brier(area only).

  PYTHONPATH=src .venv/bin/python -I tools/objectnav/l3/layout_ps.py --run runs/objectnav/l3-nsadj-dev40 \
      --emb runs/objectnav/l3-rerender/l3-nsadj-dev40 --gt runs/objectnav/l3-p2b-gt --graph runs/objectnav/l3-layout/gt_room_graph_dev.json \
      --split dev --out runs/objectnav/l3-layout/L3_PS.txt
"""
import argparse, collections as C, gzip, json, math, os, sys
from pathlib import Path

import numpy as np
from scipy import ndimage

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from explore_replay import Ctx, WALL_W, TAU  # noqa: E402
from layout_branches import portal_bn, portal_rc, merge, BEYOND_M, LEVEL_DZ  # noqa: E402
from p2b_eval import cells_of, locate  # noqa: E402
from neusymnav.objectnav.l3.room_type_v3 import RoomTypeV3  # noqa: E402
from neusymnav.objectnav.l3.room_scope import room_types  # noqa: E402
from neusymnav.objectnav.l3.in_room import room_of  # noqa: E402
from neusymnav.objectnav.paper.planner import DistanceField, wall_penalty  # noqa: E402

HALF_FOV = math.radians(39.5)
VARIANTS = ('full', 'area', 'no_view', 'no_kb', 'no_obj')


def auc(scores, labels):
    s = np.asarray(scores, float); y = np.asarray(labels, bool)
    if y.all() or not y.any():
        return float('nan')
    r = np.argsort(np.argsort(s)) + 1.0
    for v in np.unique(s):                       # average ranks of ties
        k = s == v; r[k] = r[k].mean()
    n1, n0 = y.sum(), (~y).sum()
    return float((r[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def reachable(adj, start, avoid, targets):
    if start is None or start == avoid or start not in adj:
        return False
    seen, st = {start}, [start]
    while st:
        u = st.pop()
        if u in targets:
            return True
        for v in adj.get(u, []):
            if v != avoid and v not in seen:
                seen.add(v); st.append(v)
    return False


def main():
    ap = argparse.ArgumentParser()
    for k in ('run', 'emb', 'gt', 'graph', 'split', 'out'):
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
    Araw = {r: row for r, row in kb['adjacency'].items() if not r.startswith('_')}
    Ahat = {r: {c: v / sum(row.values()) for c, v in row.items()} for r, row in Araw.items()}
    objroom = {l: v for l, v in kb['object_room'].items() if not l.startswith('_')}
    graph = json.loads(Path(a.graph).read_text())
    run = Path(a.run); gts = {}
    rows = []                                    # one per branch: decision id, marked, label, scores per variant
    ndec = 0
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
        adj = graph[ep.scene_short]
        T = {gt['region_of'][o] for o in ep.target_object_ids if o in gt['region_of']}
        z0 = rec['positions'][0][1]
        owner = {c: rid for rid, r in gt['regions'].items() if r.get('grid') and abs(float(r['floor_z']) - z0) < LEVEL_DZ
                 for c in cells_of(r['grid'])[1]}
        ctx = Ctx(rec, frames, embs, text, types, clf, kb)
        scope_idx = [clf.types.index(t) for t in types]
        views = []                                # (xy, yaw, p)
        entered = False
        for i in range(len(frames)):
            s, xy = ctx.step(i)
            e = embs.get(s)
            if e is not None:
                Tm = np.asarray(frames[i]['T_world_camera'], float); yaw = math.atan2(Tm[1, 2], Tm[0, 2])
                lg = TAU * np.array([e.astype(np.float32) @ text[pp] for pp in ctx.room_prompts])
                p = np.exp(lg - lg.max()); p /= p.sum(); views.append((xy, yaw, p, s))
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
            if sum(bool(p) for p in paths) < 2:
                continue
            fr = [f for f, p in zip(fr, paths) if p]; paths = [p for p in paths if p]
            unknown = ~m.level.explored
            labels2 = []
            for f, pth in zip(fr, paths):
                r0, c0 = f.cell; k = int(round(1.0 / m.res))
                win = unknown[max(0, r0 - k):r0 + k + 1, max(0, c0 - k):c0 + k + 1]
                rr, cc = np.nonzero(win); pt = f.xy
                if len(rr):
                    tgt = m.xy((int(rr.mean()) + max(0, r0 - k), int(cc.mean()) + max(0, c0 - k)))
                    v = np.array(tgt) - np.array(f.xy); n = np.linalg.norm(v)
                    if n > 1e-6: pt = tuple(np.array(f.xy) + BEYOND_M * v / n)
                seq = [locate(m.xy(c), owner, 0.3) for c in pth] + [locate(pt, owner, 0.3)]
                fx = next((x for x in seq if x is not None and x != g_robot), None)
                labels2.append(fx if fx is not None else (g_robot if any(x == g_robot for x in seq) else None))
            clr = ndimage.distance_transform_edt(~m.level.obstacle)
            cur = room_of(ctx.rooms, xy, 0.5) if ctx.rooms.origin is not None else 0
            bn = [portal_bn(p, clr, m.res) for p in paths]
            rc = [portal_rc(p, m, ctx.rooms, cur) if ctx.rooms.origin is not None else None for p in paths]
            both = []
            for p, x, y in zip(paths, bn, rc):
                idx = {c: j for j, c in enumerate(p)}
                cand = [c for c in (x, y) if c is not None]
                both.append(min(cand, key=lambda c: idx[c]) if cand else None)
            br = merge(both, m.res)
            keys = sorted({b for b in br if b is not None})
            if not keys:
                continue
            # A_b: unknown cells in the house box -> nearest frontier centre
            ob = np.argwhere(m.level.obstacle)
            if not len(ob):
                continue
            k1 = int(round(1.0 / m.res))
            r_lo, c_lo = np.maximum(ob.min(0) - k1, 0); r_hi, c_hi = np.minimum(ob.max(0) + k1 + 1, unknown.shape)
            uc = np.argwhere(unknown[r_lo:r_hi, c_lo:c_hi]) + [r_lo, c_lo]
            fc = np.array([f.cell for f in fr], float)
            area = C.Counter()
            if len(uc):
                step = max(1, len(uc) // 20000)
                uc = uc[::step]
                d2 = ((uc[:, None, :] - fc[None, :, :]) ** 2).sum(-1)
                near = d2.argmin(1)
                for j, n_ in C.Counter(near.tolist()).items():
                    area['here' if br[j] is None else br[j]] += n_ * step * m.res ** 2
            # prior from the current room's views
            if cur:
                inside = [p for v, _, p, _s in views if room_of(ctx.rooms, v, 0.5) == cur]
            else:
                inside = []
            q = np.mean(inside if inside else [p for _, _, p, _s in views[-10:]], 0) if views else np.full(8, 1 / 8)
            prior_open = sum(q[i0] * sum(Ahat[t0][t] for t in types) for i0, t0 in enumerate(clf.types))
            prior_here = float(sum(q[i] for i in scope_idx))
            base = len(types) / 8.0
            portal_pt = {}; portal_cell = {}
            for b, p in zip(br, both):
                if b is not None and b not in portal_pt: portal_pt[b] = m.xy(p); portal_cell[b] = p
            # house-grammar geometry (journal 04/12 "Ngữ pháp ngôi nhà")
            from neusymnav.objectnav.l3.in_room import room_shape
            shp = room_shape(ctx.rooms, cur) if cur else None
            corridor = bool(shp and shp.get('elong', 0) >= 2.0 and math.sqrt(shp['area'] / max(shp['elong'], 1e-6)) <= 1.6)
            objs = [(lab, c) for f_, lab, c in ctx.objs if f_ <= s]
            ent = {'here': dict(A=area['here'], prior=prior_here, lv=1.0, lo=1.0, pos=False, marked=False)}
            for b in keys:
                px, py = portal_pt[b]
                vs = []; vsteps = []
                for (vx, vy), yaw, p, vstep in views:
                    dist = math.hypot(px - vx, py - vy)
                    ang = abs((math.atan2(py - vy, px - vx) - yaw + math.pi) % (2 * math.pi) - math.pi)
                    if 1.0 <= dist <= 5.0 and ang <= HALF_FOV:
                        vs.append(float(p[scope_idx].sum())); vsteps.append(vstep)
                lv = float(np.clip(np.mean(vs) / base, 0.25, 4.0)) if vs else 1.0
                lo = 1.0
                for lab, c in objs:
                    l = clf.label(lab)
                    if not l or l not in objroom:
                        continue
                    j = int(((fc - np.array(m.cell(c))) ** 2).sum(1).argmin())
                    if br[j] != b or (ctx.rooms.origin is not None and room_of(ctx.rooms, c, 0.5) == cur):
                        continue
                    row = objroom[l]; lo *= sum(row.get(t, 0.0) for t in types) / len(types) / (np.mean(list(row.values())) + 1e-9)
                lo = float(np.clip(lo, 0.25, 4.0))
                labs = [l for bb, l in zip(br, labels2) if bb == b and l is not None]
                ex = C.Counter(labs).most_common(1)[0][0] if labs else None
                pos = ex is not None and ex != g_robot and reachable(adj, ex, g_robot, T)
                w_m = 2.0 * float(clr[portal_cell[b]]) * m.res
                dv = np.array([px - xy[0], py - xy[1]]); dn = float(np.linalg.norm(dv))
                cx, cy = (np.array([px, py]) + 1.5 * dv / dn) if dn > 1e-6 else (px, py)
                kk = int(round(2.0 / m.res)); cc0 = m.cell((cx, cy)); H_, W_ = unknown.shape
                rr_, cc_ = np.ogrid[-kk:kk + 1, -kk:kk + 1]; disc = rr_ ** 2 + cc_ ** 2 <= kk * kk
                r0_, c0_ = cc0[0] - kk, cc0[1] - kk
                sub = np.zeros_like(disc, bool); ok_ = np.zeros_like(disc, bool)
                ys, xs = np.nonzero(disc)
                for yy, xx in zip(ys, xs):
                    R_, Cc_ = r0_ + yy, c0_ + xx
                    if 0 <= R_ < H_ and 0 <= Cc_ < W_: ok_[yy, xx] = True; sub[yy, xx] = unknown[R_, Cc_]
                open_behind = float(sub[ok_].mean()) if ok_.any() else 0.0
                gram = dict(w_m=w_m, corridor=corridor, open_behind=open_behind, dist=dn)
                ent[b] = dict(A=area[b], prior=prior_open, lv=lv, lo=lo, pos=pos, marked=True, views=vsteps[-5:], portal=[px, py], exit=ex,
                              gram=gram,
                              exit_label=gt['regions'][ex]['label'] if ex is not None else None)
            ndec += 1
            for var in VARIANTS:
                w = {}
                for b, x in ent.items():
                    f = x['A'] + 1e-3
                    if var != 'area':
                        f *= (x['prior'] if var != 'no_kb' else 1.0) * (x['lv'] if var != 'no_view' else 1.0) * (x['lo'] if var != 'no_obj' else 1.0)
                    w[b] = f
                tot = sum(w.values())
                for b in w:
                    ent[b].setdefault('P', {})[var] = w[b] / tot
            for b, x in ent.items():
                rows.append(dict(dec=ndec, uid=u.split('dev/')[-1], step=s, b=str(b), marked=x['marked'], pos=bool(x['pos']),
                                 A=x['A'], prior=x['prior'], lv=x['lv'], lo=x['lo'], P=x['P'], views=x.get('views', []),
                                 portal=x.get('portal'), q=[float(v) for v in q], types=types, exit=x.get('exit'), exit_label=x.get('exit_label'), gram=x.get('gram')))
        print('%s done (%d decisions)' % (u, ndec), flush=True)
    L = ['L3 P_S calibration (evaluator-only), run %s; transit decisions with >= 1 marked branch: %d' % (run.name, ndec)]
    mk = [r for r in rows if r['marked']]
    L.append('marked branches %d, positive %d (%.2f); decisions with a positive marked branch %d' % (
        len(mk), sum(r['pos'] for r in mk), np.mean([r['pos'] for r in mk]), len({r['dec'] for r in mk if r['pos']})))
    res = {}
    for var in VARIANTS:
        A_ = auc([r['P'][var] for r in mk], [r['pos'] for r in mk])
        B_ = float(np.mean([(r['P'][var] - r['pos']) ** 2 for r in rows]))
        decs = C.defaultdict(list)
        for r in mk: decs[r['dec']].append(r)
        top = [max(v, key=lambda r: r['P'][var])['pos'] for v in decs.values() if len(v) >= 2 and any(r['pos'] for r in v)]
        res[var] = (A_, B_)
        L.append('  %-8s AUC %.3f  Brier %.4f  top-1 %.3f (%d decisions with >= 2 marked branches and a positive)' % (
            var, A_, B_, np.mean(top) if top else float('nan'), len(top)))
    ok = res['full'][0] >= 0.70 and res['full'][1] < res['area'][1]
    L.append('GATE L3: AUC %.3f (>= 0.70) and Brier %.4f < area-only %.4f -> %s' % (
        res['full'][0], res['full'][1], res['area'][1], 'PASS' if ok else 'FAIL'))
    lv = [r['lv'] for r in mk]; lo = [r['lo'] for r in mk]
    L.append('evidence coverage on marked branches: view LR != 1 at %.2f, object LR != 1 at %.2f' % (
        np.mean([x != 1.0 for x in lv]), np.mean([x != 1.0 for x in lo])))
    txt = '\n'.join(L); print(txt)
    Path(a.out).write_text(txt + '\n')
    with open(str(a.out).replace('.txt', '.jsonl'), 'w') as fh:
        for r in rows: fh.write(json.dumps(r) + '\n')


if __name__ == '__main__':
    main()
