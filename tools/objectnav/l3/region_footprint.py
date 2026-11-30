"""L3 R4 (EVALUATOR-ONLY): 2D footprint + shape features of every HM3D region, from the textured *.semantic.glb.

Each triangle gets its semantic object by sampling the semantic texture at the triangle's UV centroid (colour ->
semantic.txt hex -> object id -> region id). The footprint of a region is the floor-labelled triangles of that region,
rasterised on a CELL grid (vertices + centroids, then binary closing). Z is up in HM3D glb (floor z ~ 0).

Features per region: area, oriented length/width (PCA), elongation, median / p90 free width (2 x distance transform),
convex-hull solidity, adjacency degree (other regions within ADJ_GAP on the same level), doors, furniture count and
density. Writes regions.jsonl (all scenes) and REPORT.txt with descriptive stats **on dev scenes only** (design data;
test stays untouched until the pre-registered oracle v2 runs once).

  nice -n 19 .venv/bin/python -I tools/objectnav/l3/region_footprint.py --dev configs/objectnav/splits/iin_text-val-dev.json \
      --langmap ~/dl/langmap --hm3d-val <hm3d-0.2/hm3d/val> --out runs/objectnav/l3-region-footprint
"""
import argparse, collections as C, csv, glob, gzip, io, json, os, struct
import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.spatial import ConvexHull

CELL = 0.05          # m
ADJ_GAP = 0.30       # m, footprints closer than this on the same level are adjacent (main 'degree')
ADJ_GAPS = (0.30, 0.60, 1.00)  # also reported as degree_g03/g06/g10 (door thresholds are often unlabelled)
LEVEL_DZ = 0.50      # m, floor height difference that still counts as the same level
STRUCT = {'wall', 'floor', 'ceiling', 'door', 'door frame', 'window', 'window frame', 'unknown', 'stairs', 'stair',
          'railing', 'beam', 'column', 'pillar', 'light', 'ceiling light', 'baseboard', 'floor mat', 'doorframe'}


def load_glb(path):
    b = open(path, 'rb').read()
    jl, = struct.unpack('<I', b[12:16]); j = json.loads(b[20:20 + jl])
    bo = 20 + jl; bl, = struct.unpack('<I', b[bo:bo + 4]); B = b[bo + 8:bo + 8 + bl]
    return j, B


def tri_labels(j, B, codes):
    """Yield (triangle centroids, triangle vertices, object id per triangle; -1 if unmatched) per primitive."""
    def acc(i, nc):
        a = j['accessors'][i]; v = j['bufferViews'][a['bufferView']]
        o = v.get('byteOffset', 0) + a.get('byteOffset', 0)
        dt = {5126: np.float32, 5123: np.uint16, 5125: np.uint32, 5121: np.uint8}[a['componentType']]
        return np.frombuffer(B, dt, a['count'] * nc, o).reshape(-1, nc)
    imgs = {}
    for m in j['meshes']:
        for pr in m['primitives']:
            P = acc(pr['attributes']['POSITION'], 3); UV = acc(pr['attributes']['TEXCOORD_0'], 2)
            I = acc(pr['indices'], 1).reshape(-1, 3).astype(np.int64)
            src = j['textures'][j['materials'][pr['material']]['pbrMetallicRoughness']['baseColorTexture']['index']]['source']
            if src not in imgs:
                v = j['bufferViews'][j['images'][src]['bufferView']]; o = v.get('byteOffset', 0)
                imgs[src] = np.asarray(Image.open(io.BytesIO(B[o:o + v['byteLength']])).convert('RGB'))
            im = imgs[src]; h, w = im.shape[:2]
            uv = UV[I].mean(1)
            x = np.clip((uv[:, 0] % 1) * w, 0, w - 1).astype(int); y = np.clip((uv[:, 1] % 1) * h, 0, h - 1).astype(int)
            c = im[y, x].astype(np.int64); code = (c[:, 0] << 16) | (c[:, 1] << 8) | c[:, 2]
            oid = np.array([codes.get(int(k), -1) for k in code]) if len(code) else np.zeros(0, int)
            yield P[I].mean(1), P[I], oid


_LAT = {}


def raster(T):
    """T: (n,3,2) xy triangles -> grid cells covered (barycentric lattice with spacing <= CELL/2)."""
    e = np.linalg.norm(T - np.roll(T, 1, axis=1), axis=2).max(1)
    m = np.clip(np.ceil(e / (CELL / 2)).astype(int), 1, 400)
    out = [np.floor(T.reshape(-1, 2) / CELL).astype(np.int64)]
    for mm in np.unique(m):
        if mm not in _LAT:
            i, jj = np.meshgrid(np.arange(mm + 1), np.arange(mm + 1)); s = (i + jj) <= mm
            a = i[s] / mm; b = jj[s] / mm; _LAT[mm] = np.stack([1 - a - b, a, b], 1)
        W = _LAT[mm]; t = T[m == mm]
        p = np.einsum('kv,nvd->nkd', W, t).reshape(-1, 2)
        out.append(np.unique(np.floor(p / CELL).astype(np.int64), axis=0))
    return np.unique(np.concatenate(out), axis=0)


def shape(cells):
    """cells: (n,2) int grid coords of one footprint -> shape features."""
    if len(cells) < 4:
        return None
    lo = cells.min(0); g = np.zeros(tuple(cells.max(0) - lo + 3), bool); g[tuple((cells - lo + 1).T)] = True
    g = ndimage.binary_closing(g, iterations=2) | g
    g = ndimage.binary_fill_holes(g)
    pts = np.argwhere(g) * CELL
    area = g.sum() * CELL * CELL
    q = pts - pts.mean(0); ev, evec = np.linalg.eigh(np.cov(q.T)); proj = q @ evec
    rng = proj.max(0) - proj.min(0) + CELL; length, width = float(rng.max()), float(rng.min())
    dt = ndimage.distance_transform_edt(g) * CELL; inner = dt[g]
    try:
        hull = ConvexHull(pts).volume
    except Exception:
        hull = area
    return dict(area=round(float(area), 3), length=round(length, 3), width=round(width, 3),
                elong=round(length / max(width, CELL), 3),
                width_med=round(2 * float(np.median(inner)), 3), width_p90=round(2 * float(np.percentile(inner, 90)), 3),
                solidity=round(float(area / max(hull, 1e-6)), 3)), g, lo - 1


def main():
    ap = argparse.ArgumentParser()
    for k in ('dev', 'langmap', 'hm3d_val', 'out'):
        ap.add_argument('--' + k.replace('_', '-'), required=True)
    a = ap.parse_args()
    dev = set(json.load(open(a.dev))['dev_scenes']); root = os.path.expanduser(a.langmap)
    os.makedirs(a.out, exist_ok=True)
    rows = []; match = C.Counter()
    for f in sorted(glob.glob(root + '/annotations/*.json.gz')):
        sf = os.path.basename(f)[:-8]; scene = sf.split('-')[1]; split = 'dev' if scene in dev else 'test'
        labels = {rid: ra['region_category'] for rid, ra in json.load(gzip.open(f))['region_annotation'].items()}
        sem = {}; codes = {}
        for line in open('%s/%s/%s.semantic.txt' % (a.hm3d_val, sf, scene)).read().splitlines()[1:]:
            p = next(csv.reader([line])); oid = int(p[0]); sem[oid] = (p[2].lower().strip(), int(p[3])); codes[int(p[1], 16)] = oid
        j, B = load_glb('%s/%s/%s.semantic.glb' % (a.hm3d_val, sf, scene))
        floor_pts = C.defaultdict(list); floor_z = C.defaultdict(list)
        for cen, V, oid in tri_labels(j, B, codes):
            match['tri'] += len(oid); match['matched'] += int((oid >= 0).sum())
            for o in np.unique(oid[oid >= 0]):
                name, r = sem[int(o)]
                if name != 'floor':
                    continue
                k = oid == o
                floor_pts[r].append(raster(V[k][:, :, :2])); floor_z[r].append(cen[k, 2])
        objs = C.defaultdict(list)
        for oid, (name, r) in sem.items():
            objs[r].append(name)
        feats = {}; masks = {}
        for r, pl in floor_pts.items():
            cells = np.unique(np.concatenate(pl), axis=0); res = shape(cells)
            if res is None:
                continue
            feats[r], g, off = res; masks[r] = (g, off, float(np.median(np.concatenate(floor_z[r]))))
        # adjacency on the same level: dilate by ADJ_GAP and test overlap in world grid
        base = {r: set(map(tuple, np.argwhere(g) + off)) for r, (g, off, _) in masks.items()}
        nbs = {}
        for gap in ADJ_GAPS:
            dil = int(round(gap / CELL))
            world = {r: set(map(tuple, np.argwhere(ndimage.binary_dilation(np.pad(g, dil), iterations=dil)) + off - dil))
                     for r, (g, off, _) in masks.items()}
            nbs[gap] = {r: [s for s in feats if s != r and abs(masks[s][2] - masks[r][2]) < LEVEL_DZ and world[r] & base[s]] for r in feats}
        for r in feats:
            nb = nbs[ADJ_GAP][r]
            feats[r].update({'degree_g%02d' % round(gap * 10): len(nbs[gap][r]) for gap in ADJ_GAPS})
            furn = [n for n in objs[r] if n not in STRUCT]
            feats[r].update(degree=len(nb), neighbors=['region_%d' % s for s in sorted(nb)],
                            doors=sum(n == 'door' for n in objs[r]), furniture=len(furn),
                            furn_density=round(len(furn) / max(feats[r]['area'], 0.1), 3), floor_z=round(masks[r][2], 3))
        for rid, lab in labels.items():
            r = int(rid.split('_')[1])
            rows.append(dict(scene=sf, split=split, region=rid, label=lab, has_floor=r in feats, **feats.get(r, {})))
        print(sf, split, 'regions', len(labels), 'with footprint', sum(int(k.split('_')[1]) in feats for k in labels), flush=True)
    with open(a.out + '/regions.jsonl', 'w') as fo:
        for r in rows:
            fo.write(json.dumps(r) + '\n')
    # descriptive stats, dev only
    keys = ('area', 'length', 'width', 'elong', 'width_med', 'width_p90', 'solidity', 'degree', 'degree_g06', 'degree_g10', 'doors', 'furniture', 'furn_density')
    out = ['triangles matched to a semantic object: %.3f' % (match['matched'] / max(match['tri'], 1)),
           'regions: %d, with floor footprint: %d' % (len(rows), sum(r['has_floor'] for r in rows)),
           '== DEV ONLY (design data). median [p25, p75] per LangMap label (labels with n >= 2)']
    dv = [r for r in rows if r['split'] == 'dev' and r['has_floor']]
    groups = C.defaultdict(list)
    for r in dv:
        groups[r['label']].append(r)
    groups['ALL non-hall'] = [r for r in dv if 'Hall' not in r['label']]
    for lab, g in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        if len(g) < 2:
            continue
        out.append('%s (n=%d)' % (lab, len(g)))
        for k in keys:
            v = np.array([r[k] for r in g], float)
            out.append('    %-12s %7.2f [%6.2f, %6.2f]' % (k, np.median(v), np.percentile(v, 25), np.percentile(v, 75)))
    nofloor = C.Counter(r['label'] for r in rows if r['split'] == 'dev' and not r['has_floor'])
    out.append('dev regions without floor footprint by label: %s' % dict(nofloor))
    txt = '\n'.join(out); print(txt); open(a.out + '/REPORT.txt', 'w').write(txt + '\n')


if __name__ == '__main__':
    main()
