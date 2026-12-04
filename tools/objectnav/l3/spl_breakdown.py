#!/usr/bin/env python3
"""Where does the extra path go? Excess-path breakdown of a LangMap room-task run (EVALUATOR-ONLY, offline;
journal L3-sequential 03/12, SPL analysis).

Per step t the geodesic distance to the nearest goal view point dtg(t) is computed on the scene navmesh (same sensorless
geodesic as score_trajectories.py, no rendering, no policy). With s_t the length moved and g_t = dtg(t-1) - dtg(t) the
progress, the step's waste is w_t = s_t - g_t >= 0, and  path length L = (dtg(0) - dtg(end)) + sum w_t  exactly.
Each step's waste is attributed to:
  phase   : pre_entry   (before the first step inside a target region T),
            in_T_search (from entry to the closest approach), after_closest (after it);
  region  : T, route (a region the start->goal shortest path crosses), off_route (any other region), none;
  state   : policy state at that step (EXPLORE / APPROACH / FACE / VERIFY ...; from the policy events);
  revisit : the robot had been within REVISIT_M of this position more than REVISIT_GAP steps earlier.
Off-route regions are listed with their GT label (evaluator side). Counterfactual SPL "minus category c" uses
L' = L - W_c (an upper bound on what removing that waste could give; the steps are not re-simulated).

  PYTHONPATH=src ~/miniconda3/envs/habitat/bin/python -I tools/objectnav/l3/spl_breakdown.py \
      --run runs/objectnav/l3-nsadj-dev40 --gt runs/objectnav/l3-p2b-gt --split dev \
      --out runs/objectnav/l3-nsadj-dev40/SPL_BREAKDOWN
"""
import argparse, collections as C, gzip, json, math, os, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from p2b_eval import cells_of, locate  # noqa: E402

LEVEL_DZ = 1.0
NEAR_M = 0.3
REVISIT_M = 0.5
REVISIT_GAP = 20
ROUTE_STEP_M = 0.1


def region_locator(gt):
    """Per-floor owner maps; locate(position) -> region id or None (same floor as the position)."""
    floors = {}
    def owner_for(y):
        key = round(y, 1)
        if key not in floors:
            floors[key] = {c: rid for rid, r in gt['regions'].items() if r.get('grid') and abs(float(r['floor_z']) - y) < LEVEL_DZ
                           for c in cells_of(r['grid'])[1]}
        return floors[key]
    return lambda p: locate((p[0], -p[2]), owner_for(p[1]), NEAR_M)


def densify(points, step=ROUTE_STEP_M):
    out = []
    for a, b in zip(points[:-1], points[1:]):
        a, b = np.asarray(a, float), np.asarray(b, float); n = max(1, int(np.linalg.norm(b - a) / step))
        out += [a + (b - a) * i / n for i in range(n)]
    return out + ([np.asarray(points[-1], float)] if points else [])


def state_per_step(events, n):
    st = ['SPIN'] * n; cur = 'SPIN'; ev = sorted(events, key=lambda e: e['step']); j = 0
    for t in range(n):
        while j < len(ev) and ev[j]['step'] <= t:
            cur = ev[j]['state']; j += 1
        st[t] = cur
    return st


def episode(rec, ep, sim, gt, ht):
    from neusymnav.evaluation.objectnav_metrics import snap_view_points
    vps, _ = snap_view_points(ep.view_points, lambda v: sim.pathfinder.snap_point(np.asarray(v, np.float32)))
    P = [np.asarray(p, float) for p in rec['positions']]
    dtg = np.array([ht.distance_to_goal(sim, p, vps) for p in P])
    loc = region_locator(gt)
    reg = [loc(p) for p in P]
    T = {gt['region_of'][o] for o in ep.target_object_ids if o in gt['region_of']}
    route = {loc(p) for p in densify(ht.shortest_path(sim, P[0], vps))} - {None} - T
    states = state_per_step(rec['diagnostics']['policy']['events'], len(P))
    t_entry = next((i for i, g in enumerate(reg) if g in T), None)
    fin = np.isfinite(dtg)
    k_min = int(np.argmin(np.where(fin, dtg, np.inf)))
    rows = []
    for t in range(1, len(P)):
        s = float(np.hypot(*(P[t] - P[t - 1])[[0, 2]]))
        if s < 1e-4 or not (fin[t] and fin[t - 1]):
            continue
        g = float(dtg[t - 1] - dtg[t]); w = max(0.0, s - g)
        phase = ('pre_entry' if t_entry is None or t < t_entry else 'in_T_search' if t <= k_min else 'after_closest')
        r = reg[t]; region = 'T' if r in T else 'route' if r in route else 'off_route' if r is not None else 'none'
        rev = any(np.hypot(*(P[t] - P[u])[[0, 2]]) < REVISIT_M for u in range(0, max(0, t - REVISIT_GAP)))
        rows.append(dict(t=t, s=s, w=w, phase=phase, region=region, rid=r, state=states[t], revisit=rev))
    L = sum(x['s'] for x in rows)
    return dict(dtg0=float(dtg[0]), dtg_end=float(dtg[-1]), L=L, rows=rows, T=sorted(T), t_entry=t_entry, k_min=k_min,
                route=sorted(route))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True); ap.add_argument('--gt', required=True); ap.add_argument('--split', required=True)
    ap.add_argument('--out', required=True, help='prefix: writes <out>.txt and <out>.jsonl')
    a = ap.parse_args()
    from neusymnav.objectnav import habitat_tools as ht
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
    from neusymnav.objectnav.langmap_episodes import load_langmap_set
    eps = {e.uid: e for e in load_langmap_set('langmap_room', a.split, Path(DEFAULT_HABITAT_DATA))}
    run = Path(a.run)
    outc = {json.loads(l)['uid']: json.loads(l) for l in open(run / 'score-0.25m-outcomes.jsonl')}
    recs = [json.loads(l) for l in open(run / 'trajectories.jsonl')]
    recs = [r for r in recs if r['uid'] in eps]
    recs.sort(key=lambda r: (eps[r['uid']].scene_path, r['uid']))
    res = {}; gts = {}
    for scene in sorted({eps[r['uid']].scene_path for r in recs}):
        group = [r for r in recs if eps[r['uid']].scene_path == scene]
        ep0 = eps[group[0]['uid']]
        sf = next(n for n in os.listdir(a.gt) if n.endswith(ep0.scene_short + '.json.gz'))
        gt = gts.setdefault(sf, json.load(gzip.open(os.path.join(a.gt, sf))))
        sim = ht.open_scene(scene, ep0.runtime_dataset_config, with_actions=False)
        try:
            for r in group:
                res[r['uid']] = episode(r, eps[r['uid']], sim, gt, ht)
                res[r['uid']]['labels'] = {rid: gt['regions'][rid]['label'] for rid in gt['regions']}
        finally:
            sim.close()
    out = ['SPL breakdown (evaluator-only) of %s, split %s; waste w = moved - geodesic progress, L = net + sum w' % (run.name, a.split)]
    jl = []
    for grp, sel in (('success', lambda u: outc[u]['success']), ('failure', lambda u: not outc[u]['success'])):
        U = [u for u in res if sel(u)]
        if not U: continue
        L = sum(res[u]['L'] for u in U); W = sum(x['w'] for u in U for x in res[u]['rows'])
        out.append('\n== %s: n %d, path %.1f m, waste %.1f m (%.0f %%), net progress %.1f m' % (
            grp, len(U), L, W, 100 * W / max(L, 1e-9), L - W))
        for key in ('phase', 'region', 'state', 'revisit'):
            agg = C.Counter(); n_ep = C.Counter()
            for u in U:
                per = C.Counter()
                for x in res[u]['rows']: per[x[key]] += x['w']
                agg.update(per); n_ep.update({k for k, v in per.items() if v > 0.5})
            out.append('  by %-8s ' % key + '  '.join('%s %.1f m (%.0f %%, %d ep)' % (k, v, 100 * v / max(W, 1e-9), n_ep[k])
                                                     for k, v in agg.most_common()))
        if grp == 'success':
            spl = lambda u, cut=0.0: outc[u]['dtg_start_m'] / max(outc[u]['dtg_start_m'], res[u]['L'] - cut)
            base = np.mean([spl(u) for u in U])
            out.append('  SPL over these (recomputed, path from positions) %.3f; upper bound if a waste category were removed:' % base)
            for key, val in (('phase', 'pre_entry'), ('phase', 'in_T_search'), ('phase', 'after_closest'),
                             ('region', 'off_route'), ('region', 'route'), ('region', 'T'), ('revisit', True)):
                cut = {u: sum(x['w'] for x in res[u]['rows'] if x[key] == val) for u in U}
                out.append('    - %s=%s: SPL %.3f (+%.3f)' % (key, val, np.mean([spl(u, cut[u]) for u in U]),
                                                             np.mean([spl(u, cut[u]) for u in U]) - base))
        # off-route rooms by GT label
        lab = C.Counter(); lab_ep = C.Counter()
        for u in U:
            per = C.Counter()
            for x in res[u]['rows']:
                if x['region'] == 'off_route': per[res[u]['labels'][x['rid']]] += x['w']
            lab.update(per); lab_ep.update(k for k, v in per.items() if v > 0.5)
        out.append('  off-route waste by GT room label: ' + ', '.join('%s %.1f m (%d ep)' % (k, v, lab_ep[k]) for k, v in lab.most_common(10)))
        out.append('  per episode (L / d0 / waste: pre_entry, in_T_search, after_closest | off_route, revisit; t_entry, k_min):')
        for u in sorted(U, key=lambda u: -sum(x['w'] for x in res[u]['rows'])):
            r = res[u]; ph = C.Counter(); rg = C.Counter(); rv = 0.0
            for x in r['rows']: ph[x['phase']] += x['w']; rg[x['region']] += x['w']; rv += x['w'] * x['revisit']
            short = u.split('/', 2)[-1].replace('dev/', '').replace('test/', '')
            out.append('    %-24s %-12s L %5.1f d0 %5.1f | %5.1f %5.1f %5.1f | off %5.1f rev %5.1f | entry %4s kmin %3d' % (
                short, eps[u].room_name, r['L'], r['dtg0'], ph['pre_entry'], ph['in_T_search'], ph['after_closest'],
                rg['off_route'], rv, r['t_entry'], r['k_min']))
            jl.append(dict(uid=u, success=bool(outc[u]['success']), L=r['L'], dtg0=r['dtg0'], t_entry=r['t_entry'],
                           k_min=r['k_min'], waste_phase=dict(ph), waste_region=dict(rg), waste_revisit=rv,
                           steps=[{k: x[k] for k in ('t', 's', 'w', 'phase', 'region', 'rid', 'state', 'revisit')} for x in r['rows']]))
    txt = '\n'.join(out); print(txt)
    Path(a.out + '.txt').write_text(txt + '\n')
    with open(a.out + '.jsonl', 'w') as f:
        for j in jl: f.write(json.dumps(j) + '\n')


if __name__ == '__main__':
    main()
