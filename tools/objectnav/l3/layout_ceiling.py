#!/usr/bin/env python3
"""L1 of the L3 layout plan: multi-step ceiling of branch choice on the GT room graph (EVALUATOR-ONLY, offline, no
rendering; docs/objectnav/L3-layout-plan.md, journal L3-sequential 03/12 pre-registration).

GT room graph: nodes = GT regions (p2b gt grids); representative point = navigable point of the region nearest its
centroid; two regions on one floor are adjacent when the geodesic between their points goes A -> B directly (no third
region; None gaps <= 0.5 m). A macro walker starts at the episode start, moves between representative points (geodesic),
and stops when it enters a region of T (regions holding the target objects). Sweeping a room costs KAPPA * area.
Strategies:
  a  nearest-first, sweep every room entered (approximates nsadj)
  b  oracle: shortest room path to T (no sweeps; loose lower bound)
  c  LSP-symbolic: branches = connected components of unvisited rooms touching the visited set; P_S ~ sum area * p_t,
     p_t from KB adjacency of the GT type of entered neighbours (1/8 otherwise); sweep only entered rooms of the
     requested type; order by expected cost with backtracking (R_S = 0.5 k A, R_E = k A + d)
  d  c + perfect knowledge of the type of rooms adjacent to entered ones (look through the door)
  e  nearest-first, sweep only rooms of the requested type ("leave the room" alone)
Topology is known to every strategy (optimistic about the unknown-area estimate; L2/L3 test that separately).

  PYTHONPATH=src ~/miniconda3/envs/habitat/bin/python -I tools/objectnav/l3/layout_ceiling.py --split dev \
      --gt runs/objectnav/l3-p2b-gt --nsadj runs/objectnav/l3-nsadj-dev40 --out runs/objectnav/l3-layout/L1_CEILING
"""
import argparse, gzip, itertools, json, math, os, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from p2b_eval import cells_of, locate  # noqa: E402
from spl_breakdown import region_locator, densify  # noqa: E402

KAPPA = 0.362                     # m of path per m2 explored, nsadj dev40 (L0, journal 03/12)
LEVEL_DZ = 1.0
GAP_M = 0.5
MAX_PERM = 6


def build_graph(sim, gt, ht, types_of):
    loc = region_locator(gt)
    reg = {}
    for rid, r in gt['regions'].items():
        if not r.get('grid'):
            continue
        cells = np.array(sorted(cells_of(r['grid'])[1]), float)
        if not len(cells):
            continue
        fz = float(r['floor_z']); c = cells.mean(0)
        order = np.argsort(np.hypot(cells[:, 0] - c[0], cells[:, 1] - c[1]))
        rep = None
        for k in order[:200:4]:
            x, y = (cells[k] + 0.5) * 0.1
            p = np.asarray(sim.pathfinder.snap_point(np.array([x, fz, -y], np.float32)), float)
            if np.all(np.isfinite(p)) and abs(p[1] - fz) < 0.5 and loc(p) == rid:
                rep = p; break
        if rep is None:
            continue
        reg[rid] = dict(rep=rep, fz=fz, area=float(r['area']), label=r['label'], types=types_of(r['label']),
                        box=(cells.min(0) * 0.1, (cells.max(0) + 1) * 0.1))
    adj = {r: set() for r in reg}
    ids = sorted(reg)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            A, B = reg[a], reg[b]
            if abs(A['fz'] - B['fz']) > LEVEL_DZ:
                continue
            gx = max(0.0, max(A['box'][0][0], B['box'][0][0]) - min(A['box'][1][0], B['box'][1][0]))
            gy = max(0.0, max(A['box'][0][1], B['box'][0][1]) - min(A['box'][1][1], B['box'][1][1]))
            if max(gx, gy) > GAP_M:
                continue
            pts = ht.shortest_path(sim, A['rep'], [B['rep']])
            if not pts:
                continue
            seq, none_run, ok = [], 0, True
            for p in densify(pts):
                g = loc(p)
                if g is None:
                    none_run += 1
                    if none_run > GAP_M / 0.1: ok = False; break
                    continue
                none_run = 0
                if not seq or seq[-1] != g: seq.append(g)
            if ok and seq == [a, b]:
                adj[a].add(b); adj[b].add(a)
    return reg, adj


def components(nodes, adj):
    left, out = set(nodes), []
    while left:
        s = left.pop(); comp = {s}; st = [s]
        while st:
            u = st.pop()
            for v in adj[u]:
                if v in left: left.remove(v); comp.add(v); st.append(v)
        out.append(comp)
    return out


def q_order(br):
    """Expected cost of trying branches in the given order; br = [(d, P, A)]."""
    q, alive = 0.0, 1.0
    for d, P, A in br:
        q += alive * (d + P * 0.5 * KAPPA * A + (1 - P) * (KAPPA * A + d))
        alive *= (1 - P)
    return q


def simulate(strategy, start, s_room, T, reg, adj, geo, scope, A_norm):
    if s_room in T:
        return 0.0, 0
    pos, V, cost, hops = ('start', start), {s_room}, 0.0, 0
    sweep = lambda r: strategy == 'a' or (strategy in ('c', 'd', 'e') and bool(reg[r]['types'] & scope))
    if sweep(s_room):
        cost += KAPPA * reg[s_room]['area']
    while hops < 200:
        opened = {n for v in V for n in adj[v]} - V
        if not opened:
            return None, hops
        if strategy in ('a', 'e'):
            nxt = min(opened, key=lambda n: geo(pos, n))
        else:
            comps = components(set(reg) - V, adj)
            br = []
            for c in comps:
                ent = c & opened
                if not ent:
                    continue
                e = min(ent, key=lambda n: geo(pos, n))
                w = 0.0
                for r in c:
                    nb = adj[r] & V
                    if strategy == 'd' and nb:
                        p = 1.0 if reg[r]['types'] & scope else 0.0
                    elif nb:
                        vals = []
                        for v in nb:
                            ts = reg[v]['types'] or set(A_norm)
                            vals.append(np.mean([sum(A_norm[t0][t] for t in scope) for t0 in ts]))
                        p = float(np.mean(vals))
                    else:
                        p = len(scope) / 8.0
                    w += reg[r]['area'] * p
                br.append((geo(pos, e), w, sum(reg[r]['area'] for r in c), e))
            tot = sum(b[1] for b in br)
            br = [(d, (w / tot if tot > 0 else 1.0 / len(br)), A, e) for d, w, A, e in br]
            if len(br) <= MAX_PERM:
                best = min(itertools.permutations(br), key=lambda o: q_order([(d, P, A) for d, P, A, _ in o]))
            else:
                best = sorted(br, key=lambda b: -b[1] / (2 * b[0] + KAPPA * b[2] + 1e-6))
            nxt = best[0][3]
        cost += geo(pos, nxt); pos = ('room', nxt); hops += 1
        if nxt in T:
            return cost, hops
        V.add(nxt)
        if sweep(nxt):
            cost += KAPPA * reg[nxt]['area']
    return None, hops


def oracle(start, s_room, T, reg, adj, geo):
    if s_room in T:
        return 0.0
    import heapq
    dist = {s_room: 0.0}; h = [(0.0, s_room, ('start', start))]
    while h:
        c, u, pos = heapq.heappop(h)
        if u in T:
            return c
        if c > dist.get(u, math.inf):
            continue
        for v in adj[u]:
            nc = c + geo(pos, v)
            if nc < dist.get(v, math.inf):
                dist[v] = nc; heapq.heappush(h, (nc, v, ('room', v)))
    return None


def spearman(x, y):
    rx = np.argsort(np.argsort(x)); ry = np.argsort(np.argsort(y))
    return float(np.corrcoef(rx, ry)[0, 1])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--split', required=True); ap.add_argument('--gt', required=True)
    ap.add_argument('--nsadj', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--kb', default='configs/objectnav/kb/nssearch-kb-v2.json')
    a = ap.parse_args()
    from neusymnav.objectnav import habitat_tools as ht
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
    from neusymnav.objectnav.langmap_episodes import load_langmap_set
    from neusymnav.objectnav.l3.room_scope import room_types
    kb = json.loads(Path(a.kb).read_text())
    A = {r: {c: float(v) for c, v in row.items()} for r, row in kb['adjacency'].items() if not r.startswith('_')}
    A_norm = {r: {c: v / sum(row.values()) for c, v in row.items()} for r, row in A.items()}
    types_of = lambda lab: set(room_types(lab))
    eps = load_langmap_set('langmap_room', a.split, Path(DEFAULT_HABITAT_DATA))
    brk = {json.loads(l)['uid']: json.loads(l) for l in open(Path(a.nsadj) / 'SPL_BREAKDOWN.jsonl')}
    rows, skipped, gts = [], [], {}
    for scene in sorted({e.scene_path for e in eps}):
        group = [e for e in eps if e.scene_path == scene]
        sf = next(n for n in os.listdir(a.gt) if n.endswith(group[0].scene_short + '.json.gz'))
        gt = gts.setdefault(sf, json.load(gzip.open(os.path.join(a.gt, sf))))
        sim = ht.open_scene(scene, group[0].runtime_dataset_config, with_actions=False)
        try:
            reg, adj = build_graph(sim, gt, ht, types_of)
            loc = region_locator(gt)
            cache = {}
            def geo(pos, n, start=None):
                key = (pos[0], tuple(np.round(pos[1], 3)) if pos[0] == 'start' else pos[1], n)
                if key not in cache:
                    p0 = pos[1] if pos[0] == 'start' else reg[pos[1]]['rep']
                    cache[key] = ht.distance_to_goal(sim, p0, [reg[n]['rep']])
                return cache[key]
            print('%s: %d regions, %d edges' % (group[0].scene_short, len(reg), sum(len(v) for v in adj.values()) // 2), flush=True)
            for ep in group:
                T = {gt['region_of'][o] for o in ep.target_object_ids if o in gt['region_of']} & set(reg)
                start = np.asarray(ep.start_position, float)
                s_room = loc(start)
                if s_room not in reg:
                    s_room = min(reg, key=lambda r: ht.distance_to_goal(sim, start, [reg[r]['rep']]))
                scope = set(room_types(ep.room_name))
                short = ep.uid.split('/', 2)[-1]
                if not T or not scope:
                    skipped.append((short, 'no T in graph' if not T else 'no scope')); continue
                res = {s: simulate(s, start, s_room, T, reg, adj, geo, scope, A_norm)[0] for s in ('a', 'c', 'd', 'e')}
                res['b'] = oracle(start, s_room, T, reg, adj, geo)
                if any(v is None or not math.isfinite(v) for v in res.values()):
                    skipped.append((short, 'T unreachable in graph')); continue
                b = brk.get(ep.uid)
                pre = sum(x['s'] for x in b['steps'] if x['phase'] == 'pre_entry') if b and b['t_entry'] is not None else None
                rows.append(dict(uid=short, room=ep.room_name, success=b and b['success'], nsadj_pre=pre,
                                 n_regions=len(reg), **res))
        finally:
            sim.close()
    L = ['L1 layout ceiling (evaluator-only, macro walker on the GT room graph), split %s, kappa %.3f' % (a.split, KAPPA)]
    L.append('episodes simulated %d, skipped %d: %s' % (len(rows), len(skipped), skipped))
    S = {s: np.array([r[s] for r in rows]) for s in 'abcde'}
    for s, name in (('a', 'nearest-first, sweep all'), ('e', 'nearest-first, sweep target type only'),
                    ('c', 'LSP-symbolic (KB + area)'), ('d', 'LSP-symbolic + look through doors'), ('b', 'oracle shortest room path')):
        L.append('  (%s) %-38s mean %6.2f m  median %6.2f m  reduction vs (a): sum %+.0f %%' % (
            s, name, S[s].mean(), np.median(S[s]), -100 * (1 - S[s].sum() / S['a'].sum())))
    red_b = 1 - S['b'].sum() / S['a'].sum()
    fid = [(r['a'], r['nsadj_pre']) for r in rows if r['nsadj_pre'] is not None]
    rho = spearman(np.array([f[0] for f in fid]), np.array([f[1] for f in fid])) if len(fid) > 3 else float('nan')
    L.append('fidelity: Spearman (a) vs nsadj real pre-entry path, %d episodes that entered T: %.2f (gate >= 0.5); '
             'mean nsadj pre-entry %.2f m vs (a) %.2f m' % (len(fid), rho, np.mean([f[1] for f in fid]), np.mean([f[0] for f in fid])))
    L.append('GATE L1: (b) reduction %.0f %% (stop the direction if < 25 %%) -> %s; fidelity %s' % (
        100 * red_b, 'PASS' if red_b >= 0.25 else 'STOP', 'ok' if rho >= 0.5 else 'NOT OK -> report to user'))
    L.append('per episode (a / e / c / d / b, nsadj pre-entry):')
    for r in rows:
        L.append('  %-28s %-12s %6.1f %6.1f %6.1f %6.1f %6.1f | %s' % (r['uid'], r['room'][:12], r['a'], r['e'], r['c'], r['d'], r['b'],
                                                                       '%.1f' % r['nsadj_pre'] if r['nsadj_pre'] is not None else '-'))
    txt = '\n'.join(L); print(txt)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out + '.txt').write_text(txt + '\n')
    with open(a.out + '.jsonl', 'w') as f:
        for r in rows: f.write(json.dumps(r) + '\n')


if __name__ == '__main__':
    main()
