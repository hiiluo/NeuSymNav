"""Offline DEV study (EVALUATOR-ONLY, pre-registered in journal L3-sequential 30/11): how much does online room
segmentation (HOV-SG, l3 V0) cost the v3 room classifier when the objects are GT, and does a neighbourhood
in_room recover it?

Replays the gate A evidence (B3 ObjectNav trajectories, 6 LangMap dev scenes) into IncrementalRooms, takes snapshots at
25 / 50 / 100 % of the frames, and scores every LangMap room-level task of the scene on the objects observed so far:
  (a) GT region of the object (GT objects, GT shape)                     -- ceiling
  (b) agent room containing the object (GT objects in it, room shape)    -- segmentation cost
  (c) GT objects observed within RADIUS_M of the object, no shape        -- neighbourhood in_room
  (d) objects of (c) that are also in the object's agent room, room shape -- intersection (round 2)
  (e) decision AND of (b) and (c): A if both A, R if both R, else D; (b) = U -> (c)          (round 2)
Unit: object (targets = target_object_ids, distractors = other instances of the category), best decision over the
acceptable types (R < U < D < A).

  python3 tools/objectnav/l3/merge_impact_dev.py --main-runs <main>/runs/objectnav \
      --runs paper-b3-v5-dev60,paper-b3-v1-devx107 --hm3d-val <hm3d/val> [--limit N] --out runs/objectnav/l3-merge-impact
"""
import argparse, collections as C, csv, gzip, json, math, os, re, sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
L3 = HERE.parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(L3 / 'src'))
import p2b_eval as E  # noqa: E402
import room_type_oracle_v2 as V2  # noqa: E402
from room_type_v3_core import RoomTypeV3  # noqa: E402
from neusymnav.objectnav.l3 import p2b  # noqa: E402
from neusymnav.objectnav.langmap_episodes import FIND_GOAL  # noqa: E402
from neusymnav.objectnav.paper.b4.rooms import IncrementalRooms, RoomSegConfig  # noqa: E402

FRACTIONS = (0.25, 0.5, 1.0)
RADIUS_M = 2.5
OBJ_DZ = 1.5          # object centre height above the robot base that still counts as this level
LEVEL_DZ = 0.5        # GT region floor vs robot base
EVERY = 5
DEPTH_STRIDE, DEPTH_OFF = 20, 10
ORDER = 'RUDA'
CONFIGS = ('a', 'b', 'c', 'd', 'e')


def main():
    ap = argparse.ArgumentParser()
    for k in ('main_runs', 'runs', 'hm3d_val', 'out'):
        ap.add_argument('--' + k.replace('_', '-'), required=True)
    ap.add_argument('--gt', default=str(L3 / 'runs/objectnav/l3-p2b-gt'))
    ap.add_argument('--centres', default=str(L3 / 'runs/objectnav/l3-room-type-oracle-v2/object_centres.json'))
    ap.add_argument('--langmap', default='~/dl/langmap')
    ap.add_argument('--limit', type=int, default=0)
    a = ap.parse_args()
    root = os.path.expanduser(a.langmap)
    clf = RoomTypeV3(*(json.load(open(L3 / p)) for p in ('configs/objectnav/kb/nssearch-kb-v2.json',
                                                         'configs/taxonomy-v1.json', 'configs/objectnav/l3/room-alias-v1.json')))
    excl = set(re.findall(r'"(\d{5}-\w+_\w+_\d+)"', open(root + '/README.hf.md').read()))
    cache = json.load(open(a.centres))
    scenes = {}

    def scene(short):
        if short in scenes: return scenes[short]
        sf = next(n[:-8] for n in os.listdir(a.gt) if n.endswith(short + '.json.gz'))
        gt = json.load(gzip.open(os.path.join(a.gt, sf + '.json.gz')))
        cen = {int(k): v for k, v in cache[sf].items()}
        objs = {}
        for line in open('%s/%s/%s.semantic.txt' % (a.hm3d_val, sf, short)).read().splitlines()[1:]:
            q = next(csv.reader([line])); o = int(q[0])
            if o in cen: objs[o] = dict(name=q[2].lower().strip(), xy=tuple(cen[o][:2]), z=cen[o][2], region='region_%s' % q[3])
        ann = json.load(gzip.open('%s/annotations/%s.json.gz' % (root, sf)))
        lvl = {}
        for e in ann['episodes_by_object_level']: lvl.setdefault(e['object_category'], set()).update(e['target_object_ids'])
        tasks = []
        for e in ann['episodes_by_room_level']:
            ok = V2.kb_types(e['room_name'])
            if '%s_room_%d' % (sf, e['episode_id']) in excl or not ok: continue
            T = [int(t.rsplit('_', 1)[1]) for t in e['target_object_ids']]
            D = [int(t.rsplit('_', 1)[1]) for t in lvl.get(e['object_category'], set()) - set(e['target_object_ids'])]
            tasks.append(dict(room=e['room_name'], ok=ok, cat=e['object_category'], T=T, D=D,
                              six=e['object_category'] in FIND_GOAL))
        reg_objs = C.defaultdict(list)
        for o, d in objs.items(): reg_objs[d['region']].append(dict(name=d['name'], center=d['xy']))
        scenes[short] = dict(gt=gt, objs=objs, tasks=tasks, reg_objs=reg_objs)
        return scenes[short]

    R = C.defaultdict(C.Counter)
    n_ep = 0
    for run in a.runs.split(','):
        d = Path(a.main_runs) / run
        for line in open(d / 'trajectories.jsonl'):
            rec = json.loads(line)
            ev = d / 'evidence' / (rec['uid'].replace('/', '_').replace('#', '_') + '.jsonl.gz')
            if not ev.exists(): continue
            S = scene(rec['uid'].split('/')[2])
            frames = [json.loads(l) for l in gzip.open(ev)]
            P = np.asarray(rec['positions'])
            seg = IncrementalRooms(RoomSegConfig())
            snaps_at = {max(0, math.ceil(f * len(frames)) - 1): f for f in FRACTIONS}
            for i, fr in enumerate(frames):
                base = float(P[min(fr['step'], len(P) - 1)][1])
                dep = np.asarray(fr['depth_small_cm'], np.float64) / 100.0
                seg.add_depth(dep, dep > 0, fr['K'], fr['T_world_camera'], base, DEPTH_STRIDE, DEPTH_OFF, DEPTH_OFF)
                if (i + 1) % EVERY == 0 or i in snaps_at:
                    seg.segment()
                if i in snaps_at:
                    score_snapshot(seg, base, S, clf, R, snaps_at[i])
            n_ep += 1
            if a.limit and n_ep >= a.limit: break
        if a.limit and n_ep >= a.limit: break
    out = ['merge impact on v3 (DEV, GT objects): episodes %d; unit = object; radius %.1f m' % (n_ep, RADIUS_M)]
    for sub in ('all', 'six'):
        out.append('== tasks: %s' % ('all LangMap room tasks (8 KB types)' if sub == 'all' else 'six Find categories'))
        for f in FRACTIONS:
            for cfgn in CONFIGS:
                k = R[(sub, f, cfgn)]; n = max(k['tasks'], 1)
                out.append('  f=%.2f (%s) tasks %5d  hit %.3f  hit-or-defer %.3f  cost %.3f/task (of %.2f)  unmatched %.3f  '
                           'distractor acc %.3f rej %.3f (%d)' % (
                               f, cfgn, k['tasks'], k['hit'] / n, k['hod'] / n, k['cost'] / n, k['n_t'] / n,
                               k['unm'] / max(k['n_t'], 1), k['d_acc'] / max(k['n_d'], 1), k['d_rej'] / max(k['n_d'], 1), k['n_d']))
    rooms = sorted({x[3] for x in R if x[0] == 'room'})
    out.append('== by commanded room, f=1.00 (hit-or-defer / distractor acc), configs ' + ' | '.join(CONFIGS))
    for rm in rooms:
        cells = []
        for cfgn in CONFIGS:
            k = R[('room', 1.0, cfgn, rm)]
            cells.append('%.2f/%.2f' % (k['hod'] / max(k['tasks'], 1), k['d_acc'] / max(k['n_d'], 1)))
        out.append('  %-32s n %4d  %s' % (rm, R[('room', 1.0, 'a', rm)]['tasks'], ' | '.join(cells)))
    txt = '\n'.join(out); print(txt)
    os.makedirs(a.out, exist_ok=True); open(os.path.join(a.out, 'REPORT.txt'), 'w').write(txt + '\n')


def score_snapshot(seg, base, S, clf, R, f):
    snap = p2b.snapshot(seg, SimpleNamespace(nodes=[]), step=0, views=0, robot_z=base)
    if not snap.get('grid'): return
    A = E.cells_of(snap['grid']); A.pop(0, None)
    owner = {c: a for a, cs in A.items() for c in cs}
    gt, objs = S['gt'], S['objs']
    level = {o: d for o, d in objs.items() if abs(d['z'] - base) < OBJ_DZ}
    room_of = {o: E.locate(d['xy'], owner) for o, d in level.items()}
    observed = {o for o, r in room_of.items() if r is not None}
    in_room = C.defaultdict(list)
    for o, r in room_of.items():
        if r is not None: in_room[r].append(dict(name=level[o]['name'], center=level[o]['xy']))
    memo = {}

    def decide(cfgn, o, ok):
        key = (cfgn, o)
        if key not in memo:
            d = objs[o]
            if cfgn == 'a':
                reg = gt['regions'].get(d['region'])
                if reg is None or not reg.get('grid') or abs(reg['floor_z'] - base) >= LEVEL_DZ:
                    shape = None
                else:
                    shape = dict(area=reg['area'], elong=reg['elong'])
                memo[key] = clf.score(S['reg_objs'][d['region']], shape)['decision']
            elif cfgn == 'b':
                r = room_of.get(o)
                memo[key] = None if r is None else clf.score(in_room[r], E.cell_shape(A[r]))['decision']
            elif cfgn == 'c':
                near = [dict(name=level[p]['name'], center=level[p]['xy']) for p in observed
                        if math.dist(level[p]['xy'], d['xy']) <= RADIUS_M]
                memo[key] = clf.score(near, None)['decision']
            elif cfgn == 'd':
                r = room_of.get(o)
                if r is None:
                    memo[key] = None
                else:
                    near = [dict(name=level[p]['name'], center=level[p]['xy']) for p in observed
                            if room_of[p] == r and math.dist(level[p]['xy'], d['xy']) <= RADIUS_M]
                    memo[key] = clf.score(near, E.cell_shape(A[r]))['decision']
            else:
                decide('b', o, ok); decide('c', o, ok)
                db, dc = memo[('b', o)], memo[('c', o)]
                if db is None:
                    memo[key] = dc
                else:
                    memo[key] = {t: 'A' if db[t] == 'A' and dc[t] == 'A' else ('R' if db[t] == 'R' and dc[t] == 'R' else 'D')
                                 for t in dc}
        dec = memo[key]
        return 'U' if dec is None else max((dec[t] for t in ok), key=ORDER.index)

    for t in S['tasks']:
        T = [o for o in t['T'] if o in observed]
        if not T: continue
        D = [o for o in t['D'] if o in observed]
        for cfgn in CONFIGS:
            dt = [decide(cfgn, o, t['ok']) for o in T]; dd = [decide(cfgn, o, t['ok']) for o in D]
            for key in [('all', f, cfgn)] + ([('six', f, cfgn)] if t['six'] else []) + [('room', f, cfgn, t['room'])]:
                k = R[key]; k['tasks'] += 1; k['n_t'] += len(T); k['n_d'] += len(D)
                k['hit'] += 'A' in dt; k['hod'] += any(x in 'AD' for x in dt); k['cost'] += dt.count('R')
                k['unm'] += dt.count('U'); k['d_acc'] += dd.count('A'); k['d_rej'] += dd.count('R')


if __name__ == '__main__':
    main()
