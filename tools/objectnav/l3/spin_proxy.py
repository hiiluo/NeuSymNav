#!/usr/bin/env python3
"""Offline proxy for "look around instead of walking": a 360 deg spin on entering a new room (EVALUATOR-ONLY; journal
L3-sequential 04/12 pre-registration). No sim, no policy change.

Replays a run (explore_replay.Ctx: obstacle map 0.1 m, HOV-SG rooms). A room entry = room_of(rooms, robot, 0.5) switches to a
non-zero id the robot never stood in before (the start room is skipped: the episode already spins there). At the entry,
V = cells visible by 360 rays (1 deg) within MAX_RANGE_M, stopped by obstacle cells, unknown not blocking (optimistic).
Steps until the next entry are grouped into trips, each ending at a step that reveals new explored cells; a trip is avoidable
when >= 80 % of the cells revealed at its end lie in V and the policy state there is EXPLORE (a spin at the entry would
have shown them). Reports avoidable path by outcome and phase, SPL upper bound (L - avoidable), entries, extra spin steps.

  PYTHONPATH=src .venv/bin/python -I tools/objectnav/l3/spin_proxy.py --run runs/objectnav/l3-nsadj-dev40 \
      --emb runs/objectnav/l3-rerender/l3-nsadj-dev40 --split dev --out runs/objectnav/l3-nsadj-dev40/SPIN_PROXY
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
from neusymnav.objectnav.l3.in_room import room_of  # noqa: E402

MAX_RANGE_M = 5.0
FRAC_IN_V = 0.8
SPIN_STEPS = 12
MAX_STEPS = 500


def visible(level, cell, res):
    n = int(MAX_RANGE_M / res); out = set(); H, W = level.obstacle.shape
    for a in range(360):
        dr, dc = math.sin(math.radians(a)), math.cos(math.radians(a))
        for k in range(1, 2 * n):
            r = int(round(cell[0] + dr * k * 0.5)); c = int(round(cell[1] + dc * k * 0.5))
            if not (0 <= r < H and 0 <= c < W): break
            out.add((r, c))
            if level.obstacle[r, c]: break
    return out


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
    rows = []
    for line in open(run / 'trajectories.jsonl'):
        rec = json.loads(line); u = rec['uid']; ep = eps.get(u); b = brk.get(u)
        tag = u.replace('/', '_').replace('#', '_')
        ev, em = run / 'evidence' / (tag + '.jsonl.gz'), Path(a.emb) / (tag + '.npz')
        types = sorted(room_types(getattr(ep, 'room_name', '') or '')) if ep else []
        if ep is None or b is None or not ev.exists() or not em.exists() or not types:
            continue
        z = np.load(em); embs = {int(s): e for s, e in zip(z['step'], z['emb'])}
        frames = [json.loads(l) for l in gzip.open(ev)]
        ctx = Ctx(rec, frames, embs, text, types, clf, kb)
        states = state_per_step(rec['diagnostics']['policy']['events'], len(rec['positions']))
        phase = {x['t']: x['phase'] for x in b['steps']}
        P = rec['positions']
        stood, start_room = set(), None
        V, cur_lvl, entries, avoid = None, None, 0, C.Counter()
        prev = None; trip_m = 0.0; trip_ph = C.Counter()
        for i in range(len(frames)):
            s, xy = ctx.step(i)
            m = ctx.map; lvl = m.level
            ex = lvl.explored
            if prev is None or prev[0] is not lvl:
                prev = (lvl, ex.copy()); continue
            new = ex & ~prev[1]; prev = (lvl, ex.copy())
            if 0 < s < len(P):
                d = math.hypot(P[s][0] - P[s - 1][0], P[s][2] - P[s - 1][2])
                trip_m += d; trip_ph[phase.get(s, 'other')] += d
            rid = room_of(ctx.rooms, xy, 0.5) if ctx.rooms.origin is not None else 0
            if rid and rid not in stood:
                stood.add(rid)
                if start_room is None:
                    start_room = rid
                else:
                    entries += 1; V = visible(lvl, m.cell(xy), m.res); cur_lvl = lvl
                    trip_m = 0.0; trip_ph = C.Counter()
                    continue
            if new.any():
                if V is not None and cur_lvl is lvl and states[min(s, len(states) - 1)] == 'EXPLORE':
                    cells = list(zip(*np.nonzero(new)))
                    if sum(c in V for c in cells) >= FRAC_IN_V * len(cells):
                        avoid.update(trip_ph)
                trip_m = 0.0; trip_ph = C.Counter()
        o = outc[u]
        rows.append(dict(uid=u.split('dev/')[-1], success=bool(o['success']), L=b['L'], d0=o['dtg_start_m'], steps=o['steps'],
                         entries=entries, avoid=dict(avoid), avoid_m=sum(avoid.values())))
        print('%s: entries %d, avoidable %.1f m' % (u, entries, rows[-1]['avoid_m']), flush=True)
    S = [r for r in rows if r['success']]; F = [r for r in rows if not r['success']]
    L = ['Spin-on-room-entry proxy (evaluator-only), run %s, %d episodes' % (run.name, len(rows))]
    for name, R in (('success', S), ('failure', F)):
        ph = C.Counter()
        for r in R: ph.update(r['avoid'])
        L.append('  %-8s n %2d: path %.1f m, avoidable %.1f m (%.0f %%) by phase %s; room entries %d (%.1f per episode), extra spin steps %d' % (
            name, len(R), sum(r['L'] for r in R), sum(r['avoid_m'] for r in R), 100 * sum(r['avoid_m'] for r in R) / max(sum(r['L'] for r in R), 1e-9),
            {k: round(v, 1) for k, v in ph.items()}, sum(r['entries'] for r in R), np.mean([r['entries'] for r in R]), SPIN_STEPS * sum(r['entries'] for r in R)))
    spl = lambda r, cut=0.0: r['d0'] / max(r['d0'], r['L'] - cut)
    b0 = np.mean([spl(r) for r in S]); b1 = np.mean([spl(r, r['avoid_m']) for r in S])
    over = [r['uid'] for r in S if r['steps'] + SPIN_STEPS * r['entries'] > MAX_STEPS]
    L.append('SPL over successes %.3f -> upper bound %.3f (%+.3f); dev40 SPL %.3f -> %.3f' % (b0, b1, b1 - b0, sum(spl(r) for r in S) / len(rows),
                                                                                          sum(spl(r, r['avoid_m']) for r in S) / len(rows)))
    L.append('successes pushed over %d steps by the extra spins: %d %s' % (MAX_STEPS, len(over), over))
    ok = (b1 - b0) >= 0.03 and len(over) <= 1
    L.append('FILTER (SPL bound >= +0.03 and <= 1 success over budget): %s' % ('PASS' if ok else 'FAIL'))
    L.append('per episode (success, entries, steps, avoidable m):')
    for r in sorted(rows, key=lambda r: -r['avoid_m']):
        L.append('  %-24s %-5s entries %2d steps %3d avoidable %5.1f %s' % (r['uid'], r['success'], r['entries'], r['steps'], r['avoid_m'],
                                                                           {k: round(v, 1) for k, v in r['avoid'].items()}))
    txt = '\n'.join(L); print(txt); Path(a.out + '.txt').write_text(txt + '\n')
    with open(a.out + '.jsonl', 'w') as f:
        for r in rows: f.write(json.dumps(r) + '\n')


if __name__ == '__main__':
    main()
