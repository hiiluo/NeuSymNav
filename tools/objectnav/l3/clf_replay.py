"""Offline replay of room-classifier v3 variants on detector objects (EVALUATOR-ONLY; journal L3-sequential 01/12,
pre-registered). No sim, no GPU.

Data: P2b run snapshots (<run>/evidence/*.p2b.json.gz; graph detector objects [label, x, y, z, n, score] and the agent
room grid) at 50 % and 100 % of the views, plus the GT of tools/objectnav/l3/p2b_gt.py (region labels and grids).
Candidate = every detector object with a Find goal label inside a GT region whose label maps to a KB type.
Evidence as the runtime in_room (option d; variants may cut the radius or weight by distance, see weigh): objects within RADIUS of the candidate AND in the candidate's agent room
(room search 1.0 m for the candidate, 0.5 m for evidence, as l3/in_room.py); shape = that agent room.
Query = every LangMap room type: positive = the type of the candidate's GT region, negative = the others.
Proxy: the runtime reads CandidateMemory / ContextObjects (n = views), not the P2b graph objects.

  PYTHONPATH=src .venv/bin/python -I tools/objectnav/l3/clf_replay.py --run runs/objectnav/l3-p2b-dev40 \
      --gt runs/objectnav/l3-p2b-gt --out runs/objectnav/l3-clf-replay/REPORT.txt
"""
import argparse, collections as C, gzip, json, math, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
import room_type_oracle_v2 as V2  # noqa: E402
from p2b_eval import LEVEL_DZ, cell_shape, cells_of, locate  # noqa: E402
from neusymnav.objectnav.l3.room_type_v3 import RoomTypeV3  # noqa: E402

RADIUS = 2.5
ROOM_SEARCH_M, OBJ_ROOM_M = 1.0, 0.5
GOAL_LABELS = {'chair', 'bed', 'sofa', 'toilet', 'television', 'plant'}
FRACTIONS = (0.5, 1.0)
VARIANTS = {
    'V0': {},
    'EX5': dict(excl_min_views=5),
    'EV3': dict(ev_min_views=3),
    'H2': dict(g_elong_w=2.0),
}
QTYPES = sorted(set(V2.ROOM_MAP.values()) - {'utility'})     # the 7 LangMap room types on dev


def checks(snap, gt):
    """-> list of (true types, objs for the classifier, shape) for every goal-label detector object."""
    z = snap['robot_z']
    G = {rid: cells_of(r['grid'])[1] for rid, r in gt['regions'].items()
         if r.get('grid') and abs(r['floor_z'] - z) < LEVEL_DZ and V2.kb_types(r['label'])}
    A = cells_of(snap['grid']) if snap.get('grid') else {}
    A.pop(0, None)
    a_owner = {c: a for a, cs in A.items() for c in cs}
    g_owner = {c: g for g, cs in G.items() for c in cs}
    objs = [dict(name=o[0], center=(o[1], o[2]), views=int(o[4])) for o in snap['objects'] if abs(o[3] - z) < LEVEL_DZ]
    room = [locate(o['center'], a_owner, OBJ_ROOM_M) for o in objs]
    out = []
    for i, c in enumerate(objs):
        if c['name'] not in GOAL_LABELS: continue
        g = locate(c['center'], g_owner, 0.0)
        a = locate(c['center'], a_owner, ROOM_SEARCH_M)
        if g is None or a is None: continue
        ev = [dict(o, keep=(j == i), d=math.dist(o['center'], c['center'])) for j, o in enumerate(objs)
              if j == i or (room[j] == a and math.dist(o['center'], c['center']) <= RADIUS)]
        out.append((V2.kb_types(gt['regions'][g]['label']), ev, cell_shape(A[a])))
    return out


def weigh(ev, v):
    """Harness-side evidence variants: radius cut and distance weights w (the candidate itself keeps w = 1)."""
    r = v.get('radius', RADIUS); out = []
    for o in ev:
        if not o['keep'] and o['d'] > r: continue
        if 'dw' in v and not o['keep']:
            d0, d1 = v['dw']; o = dict(o, w=max(0.0, min(1.0, (d1 - o['d']) / (d1 - d0))))
        out.append(o)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True); ap.add_argument('--gt', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--kb', default='configs/objectnav/kb/nssearch-kb-v2.json')
    ap.add_argument('--taxonomy', default='configs/taxonomy-v1.json')
    ap.add_argument('--alias', default='configs/objectnav/l3/room-alias-v1.json')
    ap.add_argument('--variants', default='')
    a = ap.parse_args()
    variants = dict(VARIANTS)
    for item in filter(None, a.variants.split(';')):
        name, js = item.split('=', 1); variants[name] = json.loads(js)
    HARNESS = ('radius', 'dw')                       # evidence radius (m) and distance weights [d_full, d_zero] (m)
    clfs = {k: RoomTypeV3.load(a.kb, a.taxonomy, a.alias, **{x: y for x, y in v.items() if x not in HARNESS})
            for k, v in variants.items()}
    run = Path(a.run); gts = {}
    data = {f: [] for f in FRACTIONS}
    for p in sorted((run / 'evidence').glob('*.p2b.json.gz')):
        snaps = json.load(gzip.open(p))['snapshots']
        if not snaps: continue
        scene = p.name.split('_dev_')[-1].split('_test_')[-1].split('_room')[0]
        sf = next(n for n in os.listdir(a.gt) if n.endswith(scene + '.json.gz'))
        gt = gts.setdefault(sf, json.load(gzip.open(os.path.join(a.gt, sf))))
        final = snaps[-1]['views']
        for f in FRACTIONS:
            data[f] += checks(next(s for s in snaps if s['views'] >= f * final), gt)
    lines = ['classifier replay: run %s, radius %.1f m, query types %s' % (run.name, RADIUS, QTYPES),
             'variants: %s' % json.dumps(variants)]
    for f in FRACTIONS:
        lines.append('== snapshot fraction %.2f: %d candidates' % (f, len(data[f])))
        for k, clf in clfs.items():
            pos, neg, hp, hn = C.Counter(), C.Counter(), C.Counter(), C.Counter()
            for true, ev, shape in data[f]:
                dec = clf.score(weigh(ev, variants[k]), shape)['decision']
                for t in QTYPES:
                    (pos if t in true else neg)[dec[t]] += 1
                    if t == 'hallway': (hp if t in true else hn)[dec[t]] += 1
            r = lambda c, x: c[x] / max(sum(c.values()), 1)
            lines.append('  %-4s pos n %4d A %.3f D %.3f R %.3f | neg n %5d A %.3f R %.3f | hallway pos n %3d A %.3f R %.3f '
                         'neg n %4d A %.3f' % (k, sum(pos.values()), r(pos, 'A'), r(pos, 'D'), r(pos, 'R'), sum(neg.values()),
                                               r(neg, 'A'), r(neg, 'R'), sum(hp.values()), r(hp, 'A'), r(hp, 'R'),
                                               sum(hn.values()), r(hn, 'A')))
    txt = '\n'.join(lines); print(txt)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True); Path(a.out).write_text(txt + '\n')


if __name__ == '__main__':
    main()
