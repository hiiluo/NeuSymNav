#!/usr/bin/env python3
"""H1: how good must P_S be? Sensitivity of the L1 macro walker to controlled noise on the oracle P_S (EVALUATOR-ONLY,
offline, no rendering; journal L3-sequential 03/12 night pre-registration).

Strategy n(AUC): as layout_ceiling (c) (branches = components of unvisited rooms touching the visited set; sweep only
entered rooms of the requested type; LSP ordering with backtracking) but P_S = softmax(s_b), s_b = mu * y_b + N(0, 1),
y_b = 1 when T lies in the branch, mu = sqrt(2) * Phi^-1(AUC) (binormal), fresh noise at every decision.
Path until entering T on the episodes nsadj really entered T, vs nsadj's real pre-entry path.

  PYTHONPATH=src ~/miniconda3/envs/habitat/bin/python -I tools/objectnav/l3/layout_sensitivity.py --split dev \
      --gt runs/objectnav/l3-p2b-gt --nsadj runs/objectnav/l3-nsadj-dev40 --out runs/objectnav/l3-layout/H1_SENSITIVITY
"""
import argparse, gzip, itertools, json, math, os, sys
from pathlib import Path
from statistics import NormalDist

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from layout_ceiling import build_graph, components, q_order, KAPPA, MAX_PERM  # noqa: E402
from spl_breakdown import region_locator  # noqa: E402
from layout_ps import auc  # noqa: E402

AUCS = (0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95, 0.99)
SEEDS = 30


def simulate_noisy(start, s_room, T, reg, adj, geo, scope, mu, rng, log):
    if s_room in T:
        return 0.0
    pos, V, cost = ('start', start), {s_room}, 0.0
    if reg[s_room]['types'] & scope:
        cost += KAPPA * reg[s_room]['area']
    for _ in range(200):
        opened = {n for v in V for n in adj[v]} - V
        if not opened:
            return None
        br = []
        for c in components(set(reg) - V, adj):
            ent = c & opened
            if not ent:
                continue
            e = min(ent, key=lambda n: geo(pos, n)); y = bool(c & T)
            s = mu * y + rng.standard_normal(); log.append((s, y))
            br.append([geo(pos, e), s, sum(reg[r]['area'] for r in c), e])
        mx = max(b[1] for b in br); z = sum(math.exp(b[1] - mx) for b in br)
        br = [(d, math.exp(s - mx) / z, A, e) for d, s, A, e in br]
        if len(br) <= MAX_PERM:
            best = min(itertools.permutations(br), key=lambda o: q_order([(d, P, A) for d, P, A, _ in o]))
        else:
            best = sorted(br, key=lambda b: -b[1] / (2 * b[0] + KAPPA * b[2] + 1e-6))
        nxt = best[0][3]
        cost += geo(pos, nxt); pos = ('room', nxt)
        if nxt in T:
            return cost
        V.add(nxt)
        if reg[nxt]['types'] & scope:
            cost += KAPPA * reg[nxt]['area']
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--split', required=True); ap.add_argument('--gt', required=True)
    ap.add_argument('--nsadj', required=True); ap.add_argument('--out', required=True)
    a = ap.parse_args()
    from neusymnav.objectnav import habitat_tools as ht
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
    from neusymnav.objectnav.langmap_episodes import load_langmap_set
    from neusymnav.objectnav.l3.room_scope import room_types
    eps = load_langmap_set('langmap_room', a.split, Path(DEFAULT_HABITAT_DATA))
    brk = {json.loads(l)['uid']: json.loads(l) for l in open(Path(a.nsadj) / 'SPL_BREAKDOWN.jsonl')}
    res = {x: [] for x in AUCS}; real = []; logs = {x: [] for x in AUCS}
    for scene in sorted({e.scene_path for e in eps}):
        group = [e for e in eps if e.scene_path == scene]
        sf = next(n for n in os.listdir(a.gt) if n.endswith(group[0].scene_short + '.json.gz'))
        gt = json.load(gzip.open(os.path.join(a.gt, sf)))
        sim = ht.open_scene(scene, group[0].runtime_dataset_config, with_actions=False)
        try:
            reg, adj = build_graph(sim, gt, ht, lambda lab: set(room_types(lab)))
            loc = region_locator(gt); cache = {}
            def geo(pos, n):
                key = (pos[0], tuple(np.round(pos[1], 3)) if pos[0] == 'start' else pos[1], n)
                if key not in cache:
                    p0 = pos[1] if pos[0] == 'start' else reg[pos[1]]['rep']
                    cache[key] = ht.distance_to_goal(sim, p0, [reg[n]['rep']])
                return cache[key]
            for ep in group:
                b = brk.get(ep.uid)
                if not b or b['t_entry'] is None:
                    continue
                T = {gt['region_of'][o] for o in ep.target_object_ids if o in gt['region_of']} & set(reg)
                start = np.asarray(ep.start_position, float); s_room = loc(start)
                if s_room not in reg:
                    s_room = min(reg, key=lambda r: ht.distance_to_goal(sim, start, [reg[r]['rep']]))
                scope = set(room_types(ep.room_name))
                if not T or not scope:
                    continue
                vals = {}
                for x in AUCS:
                    mu = math.sqrt(2) * NormalDist().inv_cdf(min(x, 0.999))
                    runs = [simulate_noisy(start, s_room, T, reg, adj, geo, scope, mu, np.random.default_rng(k), logs[x]) for k in range(SEEDS)]
                    if any(v is None for v in runs):
                        vals = None; break
                    vals[x] = float(np.mean(runs))
                if vals is None:
                    continue
                for x in AUCS: res[x].append(vals[x])
                real.append(sum(s['s'] for s in b['steps'] if s['phase'] == 'pre_entry'))
        finally:
            sim.close()
    real = np.array(real)
    L = ['H1 P_S sensitivity (evaluator-only, L1 macro walker, %d seeds), %d episodes that nsadj entered T; nsadj real '
         'pre-entry mean %.2f m' % (SEEDS, len(real), real.mean())]
    first = {}
    for x in AUCS:
        v = np.array(res[x]); s_, y_ = zip(*logs[x]) if logs[x] else ([], [])
        emp = auc(s_, y_) if len(s_) else float('nan')
        red = 1 - v.sum() / real.sum()
        L.append('  AUC %.2f (empirical %.3f, %d branch scores): mean %.2f m, vs nsadj real %+.0f %%, episodes better/worse %d/%d' % (
            x, emp, len(s_), v.mean(), -100 * red, (v < real - 1).sum(), (v > real + 1).sum()))
        for thr in (0.0, 0.10, 0.20):
            if red >= thr and thr not in first: first[thr] = x
    L.append('smallest AUC with a reduction vs nsadj real of >= 0 %%: %s, >= 10 %%: %s, >= 20 %%: %s' % (
        first.get(0.0), first.get(0.10), first.get(0.20)))
    txt = '\n'.join(L); print(txt)
    Path(a.out + '.txt').write_text(txt + '\n')


if __name__ == '__main__':
    main()
