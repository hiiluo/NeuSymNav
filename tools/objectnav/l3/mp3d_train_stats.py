"""MP3D design statistics on the **train** split only (EVALUATOR-ONLY data; eval scans are never read here).
Purpose: write the MP3D -> taxonomy alias table and the v3 rule values a priori, before the single eval run.

Outputs (<out>/):
  names.tsv     raw object name, mpcat40, count, #regions, mapping by taxonomy exact/alias, by head noun, region-function mix
  REPORT.txt    region label counts; per function: shape and density medians; rule firing rates (desk-chair, table-3chairs,
                washer/dryer, stairs) per function; portal availability.

  .venv/bin/python -I tools/objectnav/l3/mp3d_train_stats.py --split configs/objectnav/splits/mp3d-benchmark.json \
      --zips ~/dl/mp3d/house_segmentations/v1/scans --kb configs/objectnav/kb/nssearch-kb-v2.json \
      --taxonomy configs/taxonomy-v1.json --out runs/objectnav/l3-mp3d-train-stats
"""
import argparse, collections as C, json, math, os, sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mp3d_house as M  # noqa: E402

FUNC = {'a': 'bathroom', 't': 'bathroom', 'b': 'bedroom', 'k': 'kitchen', 'l': 'living_room', 'f': 'living_room',
        'v': 'living_room', 'd': 'dining_room', 'D': 'dining_room', 'o': 'office', 'h': 'hallway', 'e': 'hallway',
        's': 'hallway', 'j': 'utility'}
STRUCT40 = {'wall', 'floor', 'ceiling', 'door', 'window', 'void', 'misc', 'beam', 'column', 'railing', 'stairs', 'lighting',
            'blinds', 'curtain', 'picture', 'unlabeled', ''}


def head(n):
    w = n.split()
    return w[-1] if w else ''


def main():
    ap = argparse.ArgumentParser()
    for k in ('split', 'zips', 'kb', 'taxonomy', 'out'):
        ap.add_argument('--' + k, required=True)
    a = ap.parse_args()
    train = json.load(open(a.split))['train']
    kb = json.load(open(a.kb)); kbl = {l for l in kb['object_room'] if not l.startswith('_')}
    tax = json.load(open(a.taxonomy)); cats = set(tax['categories']); alias = tax['aliases']
    def m_exact(n):
        return next((c for c in (n, alias.get(n)) if c and c in cats), None)
    def m_head(n):
        w = n.split()
        for c in (n, alias.get(n), ' '.join(w[-2:]), alias.get(' '.join(w[-2:])), head(n), alias.get(head(n))):
            if c and c in cats:
                return c
        return None
    os.makedirs(a.out, exist_ok=True)
    zips = {s: os.path.join(os.path.expanduser(a.zips), s, 'house_segmentations.zip') for s in train}
    have = [s for s, z in zips.items() if os.path.exists(z)]
    names = C.Counter(); name_regs = C.defaultdict(set); name_mp = {}; name_func = C.defaultdict(C.Counter)
    labs = C.Counter(); rows = []; portals = C.Counter()
    for s in have:
        h = M.parse(zips[s]); portals['with' if h['n_portals_header'] else 'without'] += 1
        by_r = C.defaultdict(list)
        for o in h['objects']:
            by_r[o['region']].append(o); n = o['raw']
            names[n] += 1; name_regs[n].add((s, o['region'])); name_mp[n] = o['mpcat40']
            r = h['regions'].get(o['region'])
            if r: name_func[n][FUNC.get(r['label'], 'other')] += 1
        for i, r in h['regions'].items():
            labs[r['label']] += 1
            objs = by_r[i]; sh = M.polygon_shape(r['polygons'])
            furn = [o for o in objs if o['mpcat40'] not in STRUCT40]
            kbo = {m_head(o['raw']) for o in objs} & kbl
            c = lambda o: np.array(o['center'][:2])
            chairs = [o for o in objs if head(o['raw']) == 'chair' or o['mpcat40'] == 'chair']
            desks = [o for o in objs if head(o['raw']) == 'desk']
            tables = [o for o in objs if o['raw'] in ('table', 'dining table')]
            rows.append(dict(scan=s, region=i, label=r['label'], func=FUNC.get(r['label'], 'other'),
                             area=sh['area'] if sh else None, elong=sh['elong'] if sh else None,
                             n_furn=len(furn), n_kb_unique=len(kbo),
                             desk_chair=any(np.linalg.norm(c(d) - c(ch)) <= 1.0 for d in desks for ch in chairs),
                             table_3chairs=any(sum(np.linalg.norm(c(t) - c(ch)) <= 1.2 for ch in chairs) >= 3 for t in tables),
                             washer=any('wash' in o['raw'] and 'dish' not in o['raw'] for o in objs),
                             dryer=any(head(o['raw']) == 'dryer' and 'hair' not in o['raw'] for o in objs),
                             stairs=any('stair' in o['raw'] or o['mpcat40'] == 'stairs' for o in objs),
                             bed=any(o['raw'] == 'bed' or o['mpcat40'] == 'bed' for o in objs)))
    with open(a.out + '/names.tsv', 'w') as fo:
        fo.write('name\tmpcat40\tcount\tregions\texact_alias\thead_noun\tin_kb\tfunction_mix\n')
        for n, k in names.most_common():
            mh = m_head(n)
            fo.write('%s\t%s\t%d\t%d\t%s\t%s\t%s\t%s\n' % (n, name_mp[n], k, len(name_regs[n]), m_exact(n) or '', mh or '',
                     'Y' if mh in kbl else '', ','.join('%s:%d' % x for x in name_func[n].most_common(4))))
    out = ['MP3D TRAIN ONLY: %d/%d train scans available, regions %d' % (len(have), len(train), len(rows)),
           'portals in header: %s' % dict(portals),
           'region labels: %s' % ', '.join('%s(%s):%d' % (k, M.REGION_CODES.get(k, '?'), v) for k, v in labs.most_common())]
    fr = C.defaultdict(list)
    for r in rows: fr[r['func']].append(r)
    out.append('%-12s %5s %7s %6s %8s %7s %6s %6s %6s %6s %6s %6s' % ('function', 'n', 'area', 'elong', 'kb/m2', 'furn/m2',
               'deskch', 'tab3ch', 'washer', 'dryer', 'stairs', 'bed'))
    for f, g in sorted(fr.items(), key=lambda kv: -len(kv[1])):
        med = lambda k: float(np.median([r[k] for r in g if r[k] is not None])) if any(r[k] is not None for r in g) else float('nan')
        dens = lambda k: float(np.median([r[k] / max(r['area'], 1.0) for r in g if r['area']]))
        rate = lambda k: sum(r[k] for r in g) / len(g)
        out.append('%-12s %5d %7.1f %6.2f %8.2f %7.2f %6.2f %6.2f %6.2f %6.2f %6.2f %6.2f' % (
            f, len(g), med('area'), med('elong'), dens('n_kb_unique'), dens('n_furn'), rate('desk_chair'), rate('table_3chairs'),
            rate('washer'), rate('dryer'), rate('stairs'), rate('bed')))
    cov = sum(k for n, k in names.items() if m_head(n) in kbl) / max(sum(names.values()), 1)
    out.append('object instances whose name maps (head noun) to a KB label: %.3f' % cov)
    txt = '\n'.join(out); print(txt); open(a.out + '/REPORT.txt', 'w').write(txt + '\n')
    with open(a.out + '/regions.jsonl', 'w') as fo:
        for r in rows: fo.write(json.dumps(r) + '\n')


if __name__ == '__main__':
    main()
