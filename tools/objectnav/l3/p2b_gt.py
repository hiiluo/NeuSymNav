"""P2b ground truth (EVALUATOR-ONLY): per LangMap scene, the floor footprint of every GT region on a 0.10 m grid in the
canonical_z_up_v1 frame (= semantic.glb coordinates: Habitat (x, y, z) -> (x, -z, y), checked on wardrobe_9 of
00800-TEEsavR23oF, 30/11), its floor height, LangMap label, and the GT objects (name, xy centre) of the region.
Footprints come from region_footprint.py (floor triangles rasterised at 0.05 m, closed and hole-filled) and are
pooled to 0.10 m (a coarse cell is in the region when any of its fine cells is).

  .venv/bin/python -I tools/objectnav/l3/p2b_gt.py --langmap ~/dl/langmap --hm3d-val <hm3d/val> \
      --centres runs/objectnav/l3-room-type-oracle-v2/object_centres.json --out runs/objectnav/l3-p2b-gt [--scenes a,b]
"""
import argparse, collections as C, csv, glob, gzip, json, os, sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from region_footprint import CELL, load_glb, raster, shape, tri_labels  # noqa: E402

RES = 0.10


def rle(a):
    f = a.ravel().astype(np.int64)
    if not len(f): return []
    starts = np.r_[0, np.flatnonzero(np.diff(f)) + 1]; lens = np.diff(np.r_[starts, len(f)])
    return np.stack([f[starts], lens], 1).ravel().tolist()


def main():
    ap = argparse.ArgumentParser()
    for k in ('langmap', 'hm3d_val', 'centres', 'out'):
        ap.add_argument('--' + k.replace('_', '-'), required=True)
    ap.add_argument('--scenes', default='')
    a = ap.parse_args()
    root = os.path.expanduser(a.langmap); os.makedirs(a.out, exist_ok=True)
    want = set(filter(None, a.scenes.split(','))); cache = json.load(open(a.centres))
    k = int(round(RES / CELL))
    for f in sorted(glob.glob(root + '/annotations/*.json.gz')):
        sf = os.path.basename(f)[:-8]; scene = sf.split('-')[1]
        if want and scene not in want and sf not in want: continue
        d = json.load(gzip.open(f))
        sem = {}; codes = {}
        for line in open('%s/%s/%s.semantic.txt' % (a.hm3d_val, sf, scene)).read().splitlines()[1:]:
            p = next(csv.reader([line])); oid = int(p[0]); sem[oid] = (p[2].lower().strip(), int(p[3])); codes[int(p[1], 16)] = oid
        j, B = load_glb('%s/%s/%s.semantic.glb' % (a.hm3d_val, sf, scene))
        pts = C.defaultdict(list); zs = C.defaultdict(list)
        for cen, V, oid in tri_labels(j, B, codes):
            for o in np.unique(oid[oid >= 0]):
                name, r = sem[int(o)]
                if name != 'floor': continue
                m = oid == o; pts[r].append(raster(V[m][:, :, :2])); zs[r].append(cen[m, 2])
        cen = {int(o): v for o, v in cache[sf].items()}
        regions = {}
        for rid, ra in d['region_annotation'].items():
            r = int(rid.split('_')[1])
            objs = [[n, round(cen[o][0], 3), round(cen[o][1], 3)] for o, (n, rr) in sem.items() if rr == r and o in cen]
            ent = dict(label=ra['region_category'], objects=objs, grid=None)
            if r in pts:
                res = shape(np.unique(np.concatenate(pts[r]), axis=0))
                if res is not None:
                    feats, g, off = res                      # g: bool (x index, y index) at CELL, offset off (cells)
                    idx = np.argwhere(g) + off               # fine cells (ix, iy)
                    cc = np.unique(np.floor_divide(idx, k), axis=0)    # coarse (ix, iy)
                    lo = cc.min(0); hi = cc.max(0) + 1
                    grid = np.zeros((hi[1] - lo[1], hi[0] - lo[0]), np.int8)   # rows = y, cols = x
                    grid[cc[:, 1] - lo[1], cc[:, 0] - lo[0]] = 1
                    ent.update(floor_z=round(float(np.median(np.concatenate(zs[r]))), 3), area=feats['area'],
                               elong=feats['elong'],
                               grid=dict(res=RES, origin=[round(float(lo[0] * RES), 4), round(float(lo[1] * RES), 4)],
                                         shape=list(grid.shape), rle=rle(grid)))
            regions[rid] = ent
        out = dict(scene=sf, frame='canonical_z_up_v1', res=RES, regions=regions,
                   object_level={e['object_category']: sorted(set(sum((x['target_object_ids'] for x in d['episodes_by_object_level']
                                                                       if x['object_category'] == e['object_category']), [])))
                                 for e in d['episodes_by_object_level']},
                   region_of={o: 'region_%d' % sem[int(o.rsplit('_', 1)[1])][1] for x in d['episodes_by_object_level']
                              for o in x['target_object_ids']})
        out['region_of'].update({o: 'region_%d' % sem[int(o.rsplit('_', 1)[1])][1] for x in d['episodes_by_room_level']
                                 for o in x['target_object_ids']})
        with gzip.open('%s/%s.json.gz' % (a.out, sf), 'wt') as fo:
            json.dump(out, fo)
        print(sf, 'regions', len(regions), 'with grid', sum(v['grid'] is not None for v in regions.values()), flush=True)


if __name__ == '__main__':
    main()
