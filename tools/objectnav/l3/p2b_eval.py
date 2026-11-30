"""P2b evaluator (EVALUATOR-ONLY; docs/objectnav/L3-plan.md §10.8): room classifier v3 on real trajectories.

Reads the recorder output of ``--policy find-p2b`` (``<run>/evidence/<episode_tag>.p2b.json.gz``) and the GT of
tools/objectnav/l3/p2b_gt.py. For each episode and snapshot fraction f in FRACTIONS (first snapshot with
views >= f x final views), on the robot's level (|floor z - robot z| < LEVEL_DZ):

* observed GT regions O: >= COVER of their 0.10 m floor cells inside some agent room;
* matching agent room <-> GT region: greedy one-to-one by IoU of floor cells, IoU >= MATCH_IOU;
* three tiers, v3 core (room_type_v3_core.RoomTypeV3, frozen P2a'' values):
    (i)   GT objects of g + GT shape of g                     for g in O   (classifier ceiling on what was seen)
    (ii)  detector objects inside g + GT shape of g           for g in O   (perception loss)
    (iii) detector objects inside agent room a + shape of a   for g in O, decision of the a matched to g;
          g without a match -> 'U' (unmatched: not accepted, not deferred, not rejected)   (full system)
    (b4)  B4 v4 room-type belief (SigLIP views + KB object LLR, categorical) of the matched agent room; decision:
          accept its argmax type only (like P2a). Baseline, described only, never a gate
* task = the LangMap room-level episode: acceptable types from room_name; targets T = regions of the target objects
  in O; distractors D = regions of the other same-category objects in O. A task with no observed target is not
  scored at that fraction (counted).
Measures per tier and fraction: M1 top-1, hit, hit-or-defer, cost (rejected targets / task), target unmatched,
distractor accepted / rejected, ECE (10 bins), steps to the first correct accept (tier iii).
Gates (pre-registered §10.8, tier iii, final snapshot, LangMap TEST only): cost <= 0.10, hit-or-defer >= 0.90,
distractor accepted <= 0.20, ECE <= 0.12.

  .venv/bin/python -I tools/objectnav/l3/p2b_eval.py --run runs/objectnav/<run> --split dev|test \
      --gt runs/objectnav/l3-p2b-gt --kb configs/objectnav/kb/nssearch-kb-v2.json --taxonomy configs/taxonomy-v1.json \
      --alias configs/objectnav/l3/room-alias-v1.json
"""
import argparse, collections as C, gzip, json, math, os, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
import room_type_oracle_v2 as V2  # noqa: E402
from room_type_oracle_v3 import ece10  # noqa: E402
from room_type_v3_core import RoomTypeV3  # noqa: E402

FRACTIONS = (0.25, 0.5, 1.0)
LEVEL_DZ = 0.5
COVER = 0.3
MATCH_IOU = 0.3
OBJ_RADIUS_M = 0.5
RES = 0.10
ORDER = 'RUDA'                    # worst -> best decision when several acceptable types


def unrle(code, shape):
    v = np.asarray(code, np.int64).reshape(-1, 2)
    return np.repeat(v[:, 0], v[:, 1]).reshape(shape)


def cells_of(grid):
    """grid dict (res, origin, shape, rle) -> {label: set of global (ix, iy) at RES}."""
    lab = unrle(grid['rle'], grid['shape']); res = float(grid['res']); ox, oy = grid['origin']
    rr, cc = np.nonzero(lab)
    ix = np.floor((ox + (cc + 0.5) * res) / RES).astype(int); iy = np.floor((oy + (rr + 0.5) * res) / RES).astype(int)
    out = C.defaultdict(set)
    for v, x, y in zip(lab[rr, cc], ix, iy): out[int(v)].add((int(x), int(y)))
    return out


def cell_shape(cells):
    if len(cells) < 4: return None
    p = (np.array(sorted(cells), float) + 0.5) * RES; q = p - p.mean(0)
    _, evec = np.linalg.eigh(np.cov(q.T)); rng = (q @ evec).max(0) - (q @ evec).min(0) + RES
    return dict(area=len(cells) * RES * RES, elong=float(rng.max() / max(rng.min(), RES)))


def locate(xy, owner, radius_m=OBJ_RADIUS_M):
    """owner: {(ix, iy): id}. Cell of xy, else the most common id within radius."""
    c = (int(math.floor(xy[0] / RES)), int(math.floor(xy[1] / RES)))
    if c in owner: return owner[c]
    k = int(round(radius_m / RES)); cnt = C.Counter()
    for dx in range(-k, k + 1):
        for dy in range(-k, k + 1):
            v = owner.get((c[0] + dx, c[1] + dy))
            if v is not None: cnt[v] += 1
    return cnt.most_common(1)[0][0] if cnt else None


def evaluate_snapshot(snap, gt, clf, types=None):
    """-> dict(tiers={tier: {gt_region: out of clf.score}}, O=set, match={g: a}, unmatched_agent=int)."""
    z = snap['robot_z']
    G = {rid: cells_of(r['grid'])[1] for rid, r in gt['regions'].items()
         if r.get('grid') and abs(r['floor_z'] - z) < LEVEL_DZ}
    A = cells_of(snap['grid']) if snap.get('grid') else {}
    A.pop(0, None)
    seen = set().union(*A.values()) if A else set()
    O = {g for g, cs in G.items() if len(cs & seen) >= COVER * len(cs)}
    pairs = sorted(((len(G[g] & A[a]) / len(G[g] | A[a]), g, a) for g in G for a in A if G[g] & A[a]), reverse=True)
    match, used = {}, set()
    for iou, g, a in pairs:
        if iou < MATCH_IOU: break
        if g in match or a in used: continue
        match[g] = a; used.add(a)
    a_owner = {c: a for a, cs in A.items() for c in cs}
    g_owner = {c: g for g, cs in G.items() for c in cs}
    objs = [dict(name=o[0], center=(o[1], o[2])) for o in snap['objects'] if abs(o[3] - z) < LEVEL_DZ]
    in_a, in_g = C.defaultdict(list), C.defaultdict(list)
    for o in objs:
        a = locate(o['center'], a_owner); g = locate(o['center'], g_owner)
        if a is not None: in_a[a].append(o)
        if g is not None: in_g[g].append(o)
    gshape = lambda g: dict(area=gt['regions'][g]['area'], elong=gt['regions'][g]['elong'])
    tiers = {'i': {}, 'ii': {}, 'iii': {}, 'b4': {}}
    for g in O:
        tiers['i'][g] = clf.score([dict(name=n, center=(x, y)) for n, x, y in gt['regions'][g]['objects']], gshape(g))
        tiers['ii'][g] = clf.score(in_g[g], gshape(g))
        if g in match:
            a = match[g]; tiers['iii'][g] = clf.score(in_a[a], cell_shape(A[a]))
            b = (snap.get('b4') or {}).get(str(a))
            if b is not None and types:
                P = dict(zip(types, b)); top = max(P, key=P.get)
                tiers['b4'][g] = dict(P=P, decision={t: 'A' if t == top else 'R' for t in types})
    return dict(tiers=tiers, O=O, match=match, n_agent=len(A), unmatched_agent=len(A) - len(used))


def task_outcome(res, tier, ep, gt):
    ok = V2.kb_types(ep['room_name'])
    if not ok: return None
    O = res['O']; ro = gt['region_of']
    T = {ro[o] for o in ep['target_object_ids'] if o in ro} & O
    D = ({ro[o] for o in gt['object_level'].get(ep['langmap_category'], []) if o in ro} - T) & O
    if not T: return 'no_target'
    dec = lambda g: max((res['tiers'][tier][g]['decision'][t] for t in ok), key=ORDER.index) \
        if g in res['tiers'][tier] else 'U'
    dt = [dec(g) for g in T]; dd = [dec(g) for g in D]
    return dict(n_t=len(T), n_d=len(D), hit=any(x == 'A' for x in dt), hod=any(x in 'AD' for x in dt),
                cost=sum(x == 'R' for x in dt), unmatched=sum(x == 'U' for x in dt),
                d_acc=sum(x == 'A' for x in dd), d_rej=sum(x == 'R' for x in dd))


def main():
    ap = argparse.ArgumentParser()
    for k in ('run', 'split', 'gt', 'kb', 'taxonomy', 'alias'):
        ap.add_argument('--' + k, required=True)
    ap.add_argument('--habitat-data', default=None)
    a = ap.parse_args()
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
    from neusymnav.objectnav.langmap_episodes import load_langmap_set
    clf = RoomTypeV3(json.load(open(a.kb)), json.load(open(a.taxonomy)), json.load(open(a.alias)))
    eps = {e.uid: e for e in load_langmap_set('langmap_room', a.split, Path(a.habitat_data or DEFAULT_HABITAT_DATA))}
    run = Path(a.run); done = [json.loads(l)['uid'] for l in open(run / 'trajectories.jsonl')]
    gts = {}
    TIERS = ('i', 'ii', 'iii', 'b4')
    R = {(t, f): C.Counter() for t in TIERS for f in FRACTIONS}
    E = {(t, f): [] for t in TIERS for f in FRACTIONS}
    first_accept = []; missing = 0; per_ep = []
    for uid in done:
        ep = eps.get(uid)
        if ep is None: continue
        tag = ''.join(ch if ch.isalnum() or ch in '_.-' else '_' for ch in uid)
        p = run / 'evidence' / (tag + '.p2b.json.gz')
        if not p.exists(): missing += 1; continue
        rec = json.load(gzip.open(p)); snaps, types = rec['snapshots'], rec.get('types')
        if not snaps: missing += 1; continue
        sf = next(n[:-8] for n in os.listdir(a.gt) if n.endswith(ep.scene_short + '.json.gz'))
        gt = gts.setdefault(sf, json.load(gzip.open(os.path.join(a.gt, sf + '.json.gz'))))
        epd = dict(room_name=ep.room_name, target_object_ids=ep.target_object_ids, langmap_category=ep.langmap_category)
        final = snaps[-1]['views']; row = dict(uid=uid, room=ep.room_name, views=final)
        for f in FRACTIONS:
            snap = next(s for s in snaps if s['views'] >= f * final)
            res = evaluate_snapshot(snap, gt, clf, types)
            for t in TIERS:
                k = R[(t, f)]; k['agent_rooms'] += res['n_agent']; k['agent_unmatched'] += res['unmatched_agent']
                k['observed'] += len(res['O']); k['matched'] += len(res['match'].keys() & res['O'])
                for g, out in res['tiers'][t].items():
                    okr = V2.kb_types(gt['regions'][g]['label'])
                    if okr:
                        k['m1_n'] += 1; k['m1'] += max(out['P'], key=out['P'].get) in okr
                        E[(t, f)] += [(p_, ty in okr) for ty, p_ in out['P'].items()]
                o = task_outcome(res, t, epd, gt)
                if o is None: k['oov_task'] += 1; continue
                if o == 'no_target': k['no_target'] += 1; continue
                k['tasks'] += 1
                for kk in ('n_t', 'n_d', 'hit', 'hod', 'cost', 'unmatched', 'd_acc', 'd_rej'): k[kk] += o[kk]
                if t == 'iii' and f == 1.0: row.update(hit=o['hit'], hod=o['hod'], cost=o['cost'])
        if row.get('hit'):
            for s in snaps:
                o = task_outcome(evaluate_snapshot(s, gt, clf), 'iii', epd, gt)
                if isinstance(o, dict) and o['hit']: first_accept.append(s['step']); break
        per_ep.append(row)
    q = lambda k, x, y: k[x] / max(k[y], 1)
    out = ['P2b room classifier v3 on real trajectories: run %s split %s, episodes %d scored, %d without p2b file' % (
        run.name, a.split, len(per_ep), missing)]
    for f in FRACTIONS:
        out.append('== snapshot fraction %.2f' % f)
        for t in TIERS:
            k = R[(t, f)]
            out.append('  tier %-3s M1 %.3f (%d)  tasks %d (no observed target %d, oov room %d)  hit %.3f  hit-or-defer %.3f  '
                       'cost %.3f/task (of %.2f)  target unmatched %.3f  distractor acc %.3f rej %.3f (%d)  ECE %.3f' % (
                           t, q(k, 'm1', 'm1_n'), k['m1_n'], k['tasks'], k['no_target'], k['oov_task'], q(k, 'hit', 'tasks'),
                           q(k, 'hod', 'tasks'), q(k, 'cost', 'tasks'), q(k, 'n_t', 'tasks'), q(k, 'unmatched', 'n_t'),
                           q(k, 'd_acc', 'n_d'), q(k, 'd_rej', 'n_d'), k['n_d'], ece10(E[(t, f)])))
        k = R[('iii', f)]
        out.append('  segmentation: observed GT regions %d, matched %.3f; agent rooms %d, unmatched %.3f' % (
            k['observed'], q(k, 'matched', 'observed'), k['agent_rooms'], q(k, 'agent_unmatched', 'agent_rooms')))
    out.append('steps to first correct accept (tier iii, tasks hit at the end): median %s (n %d)' % (
        int(np.median(first_accept)) if first_accept else None, len(first_accept)))
    k = R[('iii', 1.0)]
    c, h, d, e = q(k, 'cost', 'tasks'), q(k, 'hod', 'tasks'), q(k, 'd_acc', 'n_d'), ece10(E[('iii', 1.0)])
    gates = [('cost', c <= 0.10, '%.3f<=0.10' % c), ('hit-or-defer', h >= 0.90, '%.3f>=0.90' % h),
             ('distractor acc', d <= 0.20, '%.3f<=0.20' % d), ('ECE', e <= 0.12, '%.3f<=0.12' % e)]
    out.append('%s tier iii final: %s ; OVERALL %s' % ('GATE (LangMap TEST)' if a.split == 'test' else 'DEV CHECK (not a gate)',
               ' ; '.join('%s %s -> %s' % (n, s, 'PASS' if ok else 'FAIL') for n, ok, s in gates),
               'PASS' if all(ok for _, ok, _ in gates) else 'FAIL'))
    txt = '\n'.join(out); print(txt)
    (run / ('P2B_REPORT_%s.txt' % a.split)).write_text(txt + '\n')
    with open(run / ('p2b_episodes_%s.jsonl' % a.split), 'w') as fo:
        for r in per_ep: fo.write(json.dumps(r) + '\n')


if __name__ == '__main__':
    main()
