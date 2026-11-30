"""Parser for Matterport3D house_segmentations/<id>.house (format: niessner/Matterport data_organization.md).
EVALUATOR-ONLY data. Reads straight from the downloaded zip (no extraction).

parse(zip_path) -> dict(
  scan, levels{idx: z},
  regions{idx: dict(label, level, center, bbox_lo, bbox_hi, height, polygons=[(n,2) xy arrays of floor surfaces])},
  objects[dict(idx, region, raw, mpcat40, center, axes(2x3), radii(3))],
  portals[(r0, r1)]   # true region-region portals, if the header count > 0 (often 0 in v1)
)
Category names use '#' for spaces; returned lowercased with spaces.
"""
import io, os, zipfile

import numpy as np

REGION_CODES = {'a': 'bathroom', 'b': 'bedroom', 'c': 'closet', 'd': 'dining room', 'e': 'entryway/foyer/lobby',
                'f': 'familyroom', 'g': 'garage', 'h': 'hallway', 'i': 'library', 'j': 'laundryroom/mudroom',
                'k': 'kitchen', 'l': 'living room', 'm': 'meetingroom/conferenceroom', 'n': 'lounge', 'o': 'office',
                'p': 'porch/terrace/deck/driveway', 'r': 'rec/game', 's': 'stairs', 't': 'toilet', 'u': 'utilityroom/toolroom',
                'v': 'tv', 'w': 'workout/gym/exercise', 'x': 'outdoor', 'y': 'balcony', 'z': 'other room', 'B': 'bar',
                'C': 'classroom', 'D': 'dining booth', 'S': 'spa/sauna', 'Z': 'junk', '-': 'no label'}


def _name(s):
    return s.replace('#', ' ').strip().lower()


def parse(zip_path):
    scan = os.path.basename(os.path.dirname(zip_path))
    with zipfile.ZipFile(zip_path) as z:
        member = next(n for n in z.namelist() if n.endswith('.house'))
        scan = os.path.basename(member)[:-6]
        lines = io.TextIOWrapper(z.open(member), encoding='utf-8', errors='replace').read().splitlines()
    head = None; levels = {}; regions = {}; surf = {}; verts = {}; cats = {}; objs = []; portals = []
    for ln in lines:
        f = ln.split()
        if not f:
            continue
        t = f[0]
        if t == 'H':
            head = f
        elif t == 'L':
            levels[int(f[1])] = float(f[6])
        elif t == 'R':
            regions[int(f[1])] = dict(label=f[5], level=int(f[2]), center=[float(x) for x in f[6:9]],
                                      bbox_lo=[float(x) for x in f[9:12]], bbox_hi=[float(x) for x in f[12:15]],
                                      height=float(f[15]), polygons=[])
        elif t == 'S':
            surf[int(f[1])] = (int(f[2]), f[4])
        elif t == 'V':
            verts.setdefault(int(f[2]), []).append((int(f[1]), float(f[4]), float(f[5])))
        elif t == 'C':
            cats[int(f[1])] = (_name(f[3]), _name(f[5]))
        elif t == 'O':
            c = int(f[3]); raw, mp = cats.get(c, ('', ''))
            objs.append(dict(idx=int(f[1]), region=int(f[2]), category=c, center=[float(x) for x in f[4:7]],
                             axes=[[float(x) for x in f[7:10]], [float(x) for x in f[10:13]]],
                             radii=[float(x) for x in f[13:16]]))
        elif t == 'P' and len(f) >= 11 and head is not None and int(head[11]) > 0:
            # region portal form: P portal_index region0 region1 label xlo ylo zlo xhi yhi zhi ...
            try:
                portals.append((int(f[2]), int(f[3])))
            except ValueError:
                pass
    # resolve category names after all C records are read (O may precede C)
    for o in objs:
        o['raw'], o['mpcat40'] = cats.get(o['category'], ('', ''))
    for s, (r, lab) in surf.items():
        if r in regions and s in verts:
            v = sorted(verts[s]); regions[r]['polygons'].append(np.array([(x, y) for _, x, y in v]))
            regions[r].setdefault('surface_labels', []).append(lab)
    return dict(scan=scan, n_portals_header=int(head[11]) if head else 0, levels=levels, regions=regions,
                objects=objs, portals=portals)


def polygon_shape(polys):
    """Area (shoelace, sum over floor polygons), PCA length/width/elongation over polygon vertices."""
    if not polys:
        return None
    area = 0.0
    for p in polys:
        x, y = p[:, 0], p[:, 1]; area += 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))
    pts = np.concatenate(polys); q = pts - pts.mean(0)
    if len(q) < 3:
        return None
    _, evec = np.linalg.eigh(np.cov(q.T)); pr = q @ evec; rng = pr.max(0) - pr.min(0)
    L, W = float(rng.max()), float(max(rng.min(), 0.05))
    return dict(area=round(area, 3), length=round(L, 3), width=round(W, 3), elong=round(L / W, 3))
