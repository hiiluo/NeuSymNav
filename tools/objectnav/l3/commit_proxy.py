#!/usr/bin/env python3
"""Offline proxy for frontier commitment: how much path goes into pointless round trips? (EVALUATOR-ONLY; journal
L3-sequential 04/12 pre-registration "Cam kết frontier"). No sim, no policy change.

A round trip = [t, u] with the policy in EXPLORE throughout, path >= MIN_TRIP_M, robot back within RETURN_M of its position
at t, 6 < u - t <= 60 steps; the longest non-overlapping ones are taken greedily. Pointless = explored area gained in [t, u]
(replayed obstacle map, explore_replay.Ctx) < MIN_NEW_M2. Reports pointless path, SPL upper bound, and the new-area
distribution of all round trips.

  PYTHONPATH=src .venv/bin/python -I tools/objectnav/l3/commit_proxy.py --run runs/objectnav/l3-nsadj-dev40 \
      --emb runs/objectnav/l3-rerender/l3-nsadj-dev40 --split dev --out runs/objectnav/l3-nsadj-dev40/COMMIT_PROXY
"""
import argparse, collections as C, gzip, json, math, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from explore_replay import Ctx  # noqa: E402
from spl_breakdown import state_per_step  # noqa: E402
from neusymnav.objectnav.l3.room_type_v3 import RoomTypeV3  # noqa: E402
from neusymnav.objectnav.l3.room_scope import room_types  # noqa: E402

MIN_TRIP_M, RETURN_M, MIN_GAP, MAX_GAP, MIN_NEW_M2 = 2.0, 0.5, 6, 60, 1.0


def main():
    ap = argparse.ArgumentParser()
    for k in ('run', 'emb', 'split', 'out'):
        ap.add_argument('--' + k, required=True)
    a = ap.parse_args()
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
    from neusymnav.objectnav.langmap_episodes import load_langmap_set
    eps = {e.uid: e for e in load_langmap_set('langmap_room', a.split, Path(DEFAULT_HABITAT_DATA))}
    md = Path('local-assets/models/b3/siglip2-base-patch16-224')
    texts = json.loads((md / 'texts.json').read_text()); temb = np.load(md / 'text.npy').astype(np.float32)
    text = {t: temb[i] for i, t in enumerate(texts)}
    kbp = 'configs/objectnav/kb/nssearch-kb-v2.json'; kb = json.loads(Path(kbp).read_text())
    clf = RoomTypeV3.load(kbp, 'configs/taxonomy-v1.json', 'configs/objectnav/l3/room-alias-v1.json')
    run = Path(a.run)
    brk = {json.loads(l)['uid']: json.loads(l) for l in open(run / 'SPL_BREAKDOWN.jsonl')}
    outc = {json.loads(l)['uid']: json.loads(l) for l in open(run / 'score-0.25m-outcomes.jsonl')}
    rows, all_new = [], []
    for line in open(run / 'trajectories.jsonl'):
        rec = json.loads(line); u_ = rec['uid']; ep = eps.get(u_); b = brk.get(u_)
        tag = u_.replace('/', '_').replace('#', '_')
        ev, em = run / 'evidence' / (tag + '.jsonl.gz'), Path(a.emb) / (tag + '.npz')
        types = sorted(room_types(getattr(ep, 'room_name', '') or '')) if ep else []
        if ep is None or b is None or not ev.exists() or not em.exists() or not types:
            continue
        z = np.load(em); embs = {int(s): e for s, e in zip(z['step'], z['emb'])}
        frames = [json.loads(l) for l in gzip.open(ev)]
        ctx = Ctx(rec, frames, embs, text, types, clf, kb)
        area = {}
        for i in range(len(frames)):
            s, _ = ctx.step(i); area[s] = ctx.map.explored_area_m2()
        P = [(p[0], -p[2]) for p in rec['positions']]; n = len(P)
        seg = [0.0] + [math.dist(P[k], P[k - 1]) for k in range(1, n)]
        cum = np.cumsum(seg)
        st = state_per_step(rec['diagnostics']['policy']['events'], n)
        phase = {x['t']: x['phase'] for x in b['steps']}
        cands = []
        for t in range(n):
            if st[t] != 'EXPLORE': continue
            for u in range(t + MIN_GAP + 1, min(n, t + MAX_GAP + 1)):
                if st[u] != 'EXPLORE' and any(st[k] != 'EXPLORE' for k in range(t, u + 1)):
                    break
                if cum[u] - cum[t] >= MIN_TRIP_M and math.dist(P[u], P[t]) < RETURN_M:
                    cands.append((cum[u] - cum[t], t, u))
        cands.sort(reverse=True); used = np.zeros(n, bool); trips = []
        for L_, t, u in cands:
            if used[t:u + 1].any(): continue
            used[t:u + 1] = True
            a0 = max((area[k] for k in area if k <= t), default=0.0); a1 = max((area[k] for k in area if k <= u), default=a0)
            trips.append((t, u, L_, a1 - a0)); all_new.append(a1 - a0)
        pointless = [x for x in trips if x[3] < MIN_NEW_M2]
        ph = C.Counter()
        for t, u, L_, _ in pointless:
            for k in range(t + 1, u + 1): ph[phase.get(k, 'other')] += seg[k]
        o = outc[u_]
        rows.append(dict(uid=u_.split('dev/')[-1], success=bool(o['success']), L=b['L'], d0=o['dtg_start_m'], trips=len(trips),
                         pointless=len(pointless), pointless_m=sum(x[2] for x in pointless), trip_m=sum(x[2] for x in trips), phase=dict(ph)))
        print('%s: trips %d, pointless %d (%.1f m)' % (u_, len(trips), len(pointless), rows[-1]['pointless_m']), flush=True)
    S = [r for r in rows if r['success']]; F = [r for r in rows if not r['success']]
    L = ['Commitment proxy (evaluator-only), run %s, %d episodes; round trip = EXPLORE, >= %.0f m, back within %.1f m, %d-%d steps; '
         'pointless = new explored area < %.1f m2' % (run.name, len(rows), MIN_TRIP_M, RETURN_M, MIN_GAP, MAX_GAP, MIN_NEW_M2)]
    for name, R in (('success', S), ('failure', F)):
        ph = C.Counter()
        for r in R: ph.update(r['phase'])
        Lp = sum(r['L'] for r in R)
        L.append('  %-8s n %2d: path %.1f m; round trips %d (%.1f m, %.0f %%); pointless %d (%.1f m, %.0f %%) by phase %s' % (
            name, len(R), Lp, sum(r['trips'] for r in R), sum(r['trip_m'] for r in R), 100 * sum(r['trip_m'] for r in R) / max(Lp, 1e-9),
            sum(r['pointless'] for r in R), sum(r['pointless_m'] for r in R), 100 * sum(r['pointless_m'] for r in R) / max(Lp, 1e-9),
            {k: round(v, 1) for k, v in ph.items()}))
    q = np.percentile(all_new, [10, 25, 50, 75, 90]) if all_new else []
    L.append('new area per round trip (m2) percentiles 10/25/50/75/90: %s' % ', '.join('%.1f' % x for x in q))
    spl = lambda r, cut=0.0: r['d0'] / max(r['d0'], r['L'] - cut)
    b0 = np.mean([spl(r) for r in S]); b1 = np.mean([spl(r, r['pointless_m']) for r in S]); b2 = np.mean([spl(r, r['trip_m']) for r in S])
    L.append('SPL over successes %.3f -> upper bound without pointless trips %.3f (%+.3f); without ALL round trips %.3f (%+.3f)' % (
        b0, b1, b1 - b0, b2, b2 - b0))
    L.append('FILTER (bound without pointless trips >= +0.03): %s' % ('PASS' if b1 - b0 >= 0.03 else 'FAIL'))
    L.append('per episode (success, round trips, pointless, pointless m):')
    for r in sorted(rows, key=lambda r: -r['pointless_m']):
        L.append('  %-24s %-5s trips %2d pointless %2d %5.1f m' % (r['uid'], r['success'], r['trips'], r['pointless'], r['pointless_m']))
    txt = '\n'.join(L); print(txt); Path(a.out + '.txt').write_text(txt + '\n')
    with open(a.out + '.jsonl', 'w') as f:
        for r in rows: f.write(json.dumps(r) + '\n')


if __name__ == '__main__':
    main()
