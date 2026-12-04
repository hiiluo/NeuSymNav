"""Hallway model HL1 vs v3 on agent rooms of P2b snapshots (EVALUATOR-ONLY; journal L3-sequential 01/12, pre-registered).

  PYTHONPATH=src .venv/bin/python tools/objectnav/l3/hall_replay.py --run runs/objectnav/l3-p2b-dev40 --gt runs/objectnav/l3-p2b-gt
"""
import argparse, collections as C, glob, gzip, json, math, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from p2b_eval import LEVEL_DZ, MATCH_IOU, cell_shape, cells_of, locate  # noqa: E402
from neusymnav.objectnav.l3.room_type_v3 import RoomTypeV3  # noqa: E402
from neusymnav.objectnav.l3.in_room import hall_accept  # noqa: E402

ANCHORS = {'bed', 'toilet', 'bathtub', 'fridge', 'oven', 'sink', 'dishwasher', 'washing machine'}
B = math.log(1 / 7)


def hl1(objs, shape, clf):
    if not shape or shape['area'] < 1.5:
        return 0.0
    kb = {clf.label(o['name']) for o in objs} - {None}
    width = math.sqrt(shape['area'] / max(shape['elong'], 1e-6))
    x = B + 1.4 * (len(kb) <= 2) + 1.5 * (width <= 1.6) + 1.3 * (shape['elong'] >= 1.8)
    x -= 3.0 * any(o['name'] in ANCHORS or clf.label(o['name']) in ANCHORS for o in objs)
    return 1 / (1 + math.exp(-x))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True); ap.add_argument('--gt', required=True)
    a = ap.parse_args()
    clf = RoomTypeV3.load('configs/objectnav/kb/nssearch-kb-v2.json', 'configs/taxonomy-v1.json', 'configs/objectnav/l3/room-alias-v1.json')
    gts = {}; R = {f: C.Counter() for f in (0.5, 1.0)}
    for p in sorted(glob.glob(str(Path(a.run) / 'evidence/*.p2b.json.gz'))):
        snaps = json.load(gzip.open(p))['snapshots']
        if not snaps: continue
        scene = os.path.basename(p).split('_dev_')[-1].split('_room')[0]
        sf = next(n for n in os.listdir(a.gt) if n.endswith(scene + '.json.gz'))
        gt = gts.setdefault(sf, json.load(gzip.open(os.path.join(a.gt, sf))))
        for f, k in R.items():
            s = next(x for x in snaps if x['views'] >= f * snaps[-1]['views']); z = s['robot_z']
            G = {g: cells_of(r['grid'])[1] for g, r in gt['regions'].items() if r.get('grid') and abs(r['floor_z'] - z) < LEVEL_DZ}
            A = cells_of(s['grid']) if s.get('grid') else {}; A.pop(0, None)
            owner = {c: x for x, cs in A.items() for c in cs}
            objs = C.defaultdict(list)
            for o in s['objects']:
                if abs(o[3] - z) < LEVEL_DZ:
                    r = locate((o[1], o[2]), owner, 0.5)
                    if r is not None: objs[r].append(dict(name=o[0], center=(o[1], o[2])))
            # tier ii: detector objects inside each observed GT region + GT shape (segmentation removed from the question)
            seen = set().union(*A.values()) if A else set()
            g_owner = {c: g for g, cs in G.items() for c in cs}
            gobjs = C.defaultdict(list)
            for o in s['objects']:
                if abs(o[3] - z) < LEVEL_DZ:
                    g = locate((o[1], o[2]), g_owner, 0.5)
                    if g is not None: gobjs[g].append(dict(name=o[0], center=(o[1], o[2])))
            for g, cs in G.items():
                if len(cs & seen) < 0.3 * len(cs): continue
                hall = 'Hall' in gt['regions'][g]['label']
                shape = dict(area=gt['regions'][g]['area'], elong=gt['regions'][g]['elong'])
                out = clf.score(gobjs[g], shape)
                k['ii_hall' if hall else 'ii_other'] += 1
                for m, d in {'v3': out['decision']['hallway'] == 'A', 'HL1': hl1(gobjs[g], shape, clf) >= 0.5}.items():
                    if d: k[('ii', m, 'A_hall' if hall else 'A_other')] += 1
            pairs = sorted(((len(G[g] & A[x]) / len(G[g] | A[x]), g, x) for g in G for x in A if G[g] & A[x]), reverse=True)
            used_g, used_a = set(), set()
            for iou, g, x in pairs:
                if iou < MATCH_IOU: break
                if g in used_g or x in used_a: continue
                used_g.add(g); used_a.add(x)
                hall = gt['regions'][g]['label'] == 'Hall'
                shape = cell_shape(A[x]); out = clf.score(objs[x], shape)
                dec = {'v3': out['decision']['hallway'] == 'A', 'v3+HX': out['decision']['hallway'] == 'A' or hall_accept(out),
                       'HL1': hl1(objs[x], shape, clf) >= 0.5}
                k['hall' if hall else 'other'] += 1
                for m, d in dec.items():
                    if d: k[(m, 'A_hall' if hall else 'A_other')] += 1
    for f, k in R.items():
        print('== fraction %.2f: matched agent rooms: hall %d, other %d' % (f, k['hall'], k['other']))
        for m in ('v3', 'v3+HX', 'HL1'):
            tp, fp = k[(m, 'A_hall')], k[(m, 'A_other')]
            print('  %-6s recall %.2f (%d/%d)  precision %.2f (%d/%d)' % (m, tp / max(k['hall'], 1), tp, k['hall'], tp / max(tp + fp, 1), tp, tp + fp))
        print('  tier ii (observed GT regions, detector objects, GT shape): hall %d, other %d' % (k['ii_hall'], k['ii_other']))
        for m in ('v3', 'HL1'):
            tp, fp = k[('ii', m, 'A_hall')], k[('ii', m, 'A_other')]
            print('    %-6s recall %.2f (%d/%d)  precision %.2f (%d/%d)' % (m, tp / max(k['ii_hall'], 1), tp, k['ii_hall'], tp / max(tp + fp, 1), tp, tp + fp))


if __name__ == '__main__':
    main()
