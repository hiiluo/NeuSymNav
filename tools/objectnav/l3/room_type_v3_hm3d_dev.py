"""HM3D LangMap DEV check of room-type v3 (report only, not a gate; pre-registered as 'báo thêm' in P2a'').
EVALUATOR-ONLY. Never run on the LangMap test split (already used twice by P2a / P2a').
Inputs and task definition are those of P2a' (room_type_oracle_v2.py): GT objects per region, bbox centres cache,
footprints from region_footprint.py, LangMap room-level episodes. Compares v2 (frozen, TAU accept) and v3 (3-way).

  .venv/bin/python -I tools/objectnav/l3/room_type_v3_hm3d_dev.py --kb configs/objectnav/kb/nssearch-kb-v2.json \
      --taxonomy configs/taxonomy-v1.json --alias configs/objectnav/l3/room-alias-v1.json \
      --dev configs/objectnav/splits/iin_text-val-dev.json --langmap ~/dl/langmap --hm3d-val <hm3d/val> \
      --footprint runs/objectnav/l3-region-footprint/regions.jsonl \
      --centres runs/objectnav/l3-room-type-oracle-v2/object_centres.json --out runs/objectnav/l3-room-type-oracle-v3
"""
import argparse, collections as C, csv, glob, gzip, json, math, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import room_type_oracle_v2 as V2  # noqa: E402
from room_type_oracle_v3 import ece10  # noqa: E402
from room_type_v3_core import RoomTypeV3  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    for k in ('kb', 'taxonomy', 'alias', 'dev', 'langmap', 'hm3d_val', 'footprint', 'centres', 'out'):
        ap.add_argument('--' + k.replace('_', '-'), required=True)
    a = ap.parse_args()
    kb = json.load(open(a.kb)); tax = json.load(open(a.taxonomy)); types = list(kb['room_prompts'])
    clf = RoomTypeV3(kb, tax, json.load(open(a.alias)))
    llr = {}
    for lab, v in kb['object_room'].items():
        if lab.startswith('_'): continue
        p = [float(v[t]) for t in types]; m = sum(p) / len(p)
        llr[lab] = [math.log((x + V2.EPS_OBJ) / (m + V2.EPS_OBJ)) for x in p]
    cats = set(tax['categories']); alias = tax['aliases']
    to_label = lambda n: next((c for c in (n, alias.get(n)) if c and c in cats and c in llr), None)
    dev = set(json.load(open(a.dev))['dev_scenes']); root = os.path.expanduser(a.langmap)
    excl = set(re.findall(r'"(\d{5}-\w+_\w+_\d+)"', open(root + '/README.hf.md').read()))
    fps = {(r['scene'], r['region']): r for r in map(json.loads, open(a.footprint))}
    cache = json.load(open(a.centres))
    R = {s: C.Counter() for s in ('v2', 'v3')}; per = {s: C.Counter() for s in ('v2', 'v3')}; ece = {'v2': [], 'v3': []}
    for f in sorted(glob.glob(root + '/annotations/*.json.gz')):
        sf = os.path.basename(f)[:-8]; scene = sf.split('-')[1]
        if scene not in dev: continue
        d = json.load(gzip.open(f)); sem = {}
        for line in open('%s/%s/%s.semantic.txt' % (a.hm3d_val, sf, scene)).read().splitlines()[1:]:
            p = next(csv.reader([line])); sem[int(p[0])] = (p[2].lower().strip(), int(p[3]))
        cen = {int(k): v for k, v in cache[sf].items()}
        objs_in = C.defaultdict(list)
        for o, (n, r) in sem.items(): objs_in['region_%d' % r].append((o, n))
        dec = {'v2': {}, 'v3': {}}
        for rid, ra in d['region_annotation'].items():
            ok = V2.kb_types(ra['region_category']); objs = objs_in.get(rid, [])
            labs = [l for l in (to_label(n) for _, n in objs) if l]
            so = [sum(llr[l][i] for l in labs) for i in range(len(types))]
            sr, _ = V2.s_rel(objs, cen, types); fp = fps.get((sf, rid)); sg, _ = V2.s_geom(fp, len(labs))
            P2 = {t: 1 / (1 + math.exp(-(V2.B + so[i] + sr[t] + (sg if t == 'hallway' else 0)))) for i, t in enumerate(types)}
            dec['v2'][rid] = {t: 'A' if p >= V2.TAU else 'R' for t, p in P2.items()}
            shape = dict(area=fp['area'], elong=fp['elong']) if fp and fp.get('has_floor') else None
            out = clf.score([dict(name=n, center=cen[o][:2]) for o, n in objs if o in cen], shape)
            dec['v3'][rid] = out['decision']
            if ok:
                for s, P in (('v2', P2), ('v3', out['P'])):
                    R[s]['n'] += 1; R[s]['top1'] += max(P, key=P.get) in ok
                    ece[s] += [(p, t in ok) for t, p in P.items()]
        objlvl = {}
        for e in d['episodes_by_object_level']:
            objlvl.setdefault(e['object_category'], set()).update(e['target_object_ids'])
        reg_of = lambda oid: 'region_%d' % sem[int(oid.rsplit('_', 1)[1])][1]
        for e in d['episodes_by_room_level']:
            if '%s_room_%d' % (sf, e['episode_id']) in excl: continue
            ok = V2.kb_types(e['room_name'])
            if not ok: continue
            T = {reg_of(o) for o in e['target_object_ids']}
            D = {reg_of(o) for o in objlvl.get(e['object_category'], set()) - set(e['target_object_ids'])} - T
            st = lambda s, r: max((dec[s][r][t] for t in ok), key='RDA'.index)  # best decision over acceptable types
            for s in ('v2', 'v3'):
                k = R[s]; k['m2'] += 1; k['tg'] += len(T); k['d'] += len(D)
                k['hit'] += any(st(s, r) == 'A' for r in T); k['hod'] += any(st(s, r) in 'AD' for r in T)
                k['cost'] += sum(st(s, r) == 'R' for r in T); k['d_acc'] += sum(st(s, r) == 'A' for r in D)
                k['d_rej'] += sum(st(s, r) == 'R' for r in D)
                per[s][(e['room_name'], 'n')] += 1; per[s][(e['room_name'], 'hit')] += any(st(s, r) == 'A' for r in T)
                per[s][(e['room_name'], 'hod')] += any(st(s, r) in 'AD' for r in T)
    q = lambda s, x, y: R[s][x] / max(R[s][y], 1)
    out = ['HM3D LangMap DEV check of v3 (report only, not a gate). Unit: unique target/distractor REGIONS per task.']
    for s in ('v2', 'v3'):
        out.append('%s  top-1 %.3f (%d regions)  tasks %d  hit %.3f  hit-or-defer %.3f  cost %.3f/task (of %.2f)  distractor acc %.3f rej %.3f  ECE %.3f' % (
            s, q(s, 'top1', 'n'), R[s]['n'], R[s]['m2'], q(s, 'hit', 'm2'), q(s, 'hod', 'm2'), q(s, 'cost', 'm2'), q(s, 'tg', 'm2'),
            q(s, 'd_acc', 'd'), q(s, 'd_rej', 'd'), ece10(ece[s])))
    rooms = sorted({k[0] for k in per['v3']})
    for s in ('v2', 'v3'):
        out.append('  %s by commanded room (hit / hit-or-defer, n): ' % s + ', '.join(
            '%s %.2f/%.2f %d' % (r, per[s][(r, 'hit')] / per[s][(r, 'n')], per[s][(r, 'hod')] / per[s][(r, 'n')], per[s][(r, 'n')]) for r in rooms))
    txt = '\n'.join(out); print(txt); open(a.out + '/REPORT_hm3d_dev.txt', 'w').write(txt + '\n')


if __name__ == '__main__':
    main()
