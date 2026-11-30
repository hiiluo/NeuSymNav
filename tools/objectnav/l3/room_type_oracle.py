"""P2a room-type oracle (EVALUATOR-ONLY): GT objects of each HM3D region -> room type by the B4 KB v2 object
log-likelihood ratios (same formula as paper/b4/scene_graph.py FullSceneGraph.graph(), uniform view prior), compared
with the human LangMap region labels. Upper bound of the "objects -> room type" part; no perception, no SigLIP.

  python3 -I tools/objectnav/l3/room_type_oracle.py --kb configs/objectnav/kb/nssearch-kb-v2.json \
      --taxonomy configs/taxonomy-v1.json --dev configs/objectnav/splits/iin_text-val-dev.json \
      --langmap ~/dl/langmap --hm3d-val <hm3d-0.2/hm3d/val> --out runs/objectnav/l3-room-type-oracle

Pre-registered rule: docs/objectnav/journal/L3-sequential.md, "P2a".
"""
import argparse, collections as C, csv, glob, gzip, json, math, os, re

EPS_OBJ = 0.05
ROOM_MAP = {'Bedroom': 'bedroom', 'Bathroom': 'bathroom', 'Kitchen': 'kitchen', 'Living room': 'living_room',
            'Dining room': 'dining_room', 'Office': 'office', 'Hall': 'hallway', 'Laundry room': 'utility'}


def kb_types(lm_label):
    """LangMap label -> set of acceptable KB types (Tie: A & B -> {A, B}); empty if not representable."""
    names = [s.strip() for s in lm_label[4:].split('&')] if lm_label.startswith('Tie:') else [lm_label]
    return {ROOM_MAP[n] for n in names if n in ROOM_MAP}


def main():
    ap = argparse.ArgumentParser()
    for k in ('kb', 'taxonomy', 'dev', 'langmap', 'hm3d_val', 'out'):
        ap.add_argument('--' + k.replace('_', '-'), required=True)
    a = ap.parse_args()
    kb = json.load(open(a.kb)); types = list(kb['room_prompts'])
    llr = {}
    for lab, v in kb['object_room'].items():
        if lab.startswith('_'): continue
        p = [float(v[t]) for t in types]; m = sum(p) / len(p)
        llr[lab] = [math.log((x + EPS_OBJ) / (m + EPS_OBJ)) for x in p]
    tax = json.load(open(a.taxonomy)); cats = set(tax['categories']); alias = tax['aliases']
    dev = set(json.load(open(a.dev))['dev_scenes'])
    root = os.path.expanduser(a.langmap)
    excl = set(re.findall(r'"(\d{5}-\w+_\w+_\d+)"', open(root + '/README.hf.md').read()))

    def to_label(name, variant):
        n = name.lower().strip()
        cand = [n, alias.get(n)]
        if variant == 'O2':
            w = n.split()
            cand += [' '.join(w[-2:]), alias.get(' '.join(w[-2:])), w[-1] if w else None, alias.get(w[-1]) if w else None]
        for c in cand:
            if c and c in cats and c in llr:
                return c
        return None

    os.makedirs(a.out, exist_ok=True)
    res = {v: C.Counter() for v in ('O1', 'O2')}
    conf = {v: C.Counter() for v in ('O1', 'O2')}
    unrep = C.Counter(); rows = []
    for f in sorted(glob.glob(root + '/annotations/*.json.gz')):
        sf = os.path.basename(f)[:-8]; scene = sf.split('-')[1]; split = 'dev' if scene in dev else 'test'
        d = json.load(gzip.open(f)); regions = d['region_annotation']
        sem = {}
        for line in open('%s/%s/%s.semantic.txt' % (a.hm3d_val, sf, scene)).read().splitlines()[1:]:
            p = next(csv.reader([line])); sem[int(p[0])] = (p[2], int(p[3]))
        objs_in = C.defaultdict(list)
        for oid, (name, r) in sem.items():
            objs_in['region_%d' % r].append(name)
        pred = {v: {} for v in res}
        for rid, ra in regions.items():
            ok_types = kb_types(ra['region_category'])
            for v in res:
                labs = [l for l in (to_label(n, v) for n in objs_in.get(rid, [])) if l]
                logb = [0.0] * len(types)
                for l in labs:
                    logb = [x + y for x, y in zip(logb, llr[l])]
                top = types[max(range(len(types)), key=lambda i: logb[i])] if labs else None
                pred[v][rid] = top
                if not ok_types:
                    if v == 'O1': unrep[ra['region_category']] += 1
                    continue
                key = (split,)
                res[v][key + ('n',)] += 1
                if not labs:
                    res[v][key + ('no_evidence',)] += 1; continue
                res[v][key + ('with_evidence',)] += 1
                res[v][key + ('correct',)] += top in ok_types
                if not ra['region_category'].startswith('Tie:'):
                    conf[v][(next(iter(ok_types)), top)] += 1
                if v == 'O1':
                    rows.append(dict(scene=sf, region=rid, label=ra['region_category'], pred_O1=top, n_kb_objects=len(labs)))
        # M2 on room-level tasks
        objlvl = {}
        for e in d['episodes_by_object_level']:
            objlvl.setdefault(e['object_category'], set()).update(e['target_object_ids'])
        reg_of = lambda oid: 'region_%d' % sem[int(oid.rsplit('_', 1)[1])][1]
        for e in d['episodes_by_room_level']:
            if '%s_room_%d' % (sf, e['episode_id']) in excl: continue
            ok_types = kb_types(e['room_name'])
            for v in res:
                if not ok_types:
                    res[v][(split, 'm2_unrep')] += 1; continue
                T = set(e['target_object_ids']); D = objlvl.get(e['object_category'], set()) - T
                acc = lambda o: pred[v].get(reg_of(o)) in ok_types
                res[v][(split, 'm2_n')] += 1
                res[v][(split, 'm2_target_hit')] += any(acc(o) for o in T)
                res[v][(split, 'm2_d')] += len(D)
                res[v][(split, 'm2_d_rejected')] += sum(not acc(o) for o in D)
                res[v][(split, 'm2_clean')] += any(acc(o) for o in T) and all(not acc(o) for o in D)

    out = []
    for v in res:
        out.append('== variant %s (%s)' % (v, 'exact/alias' if v == 'O1' else '+ head noun'))
        for split in ('dev', 'test', 'all'):
            g = lambda k: sum(res[v][(s,) + (k,)] for s in (('dev', 'test') if split == 'all' else (split,)))
            we = g('with_evidence')
            out.append('  %-4s M1 regions %4d (no KB-object evidence %3d)  top-1 %.3f on %d with evidence  (%.3f counting no-evidence as wrong)' % (
                split, g('n'), g('no_evidence'), g('correct') / max(we, 1), we, g('correct') / max(g('n'), 1)))
            out.append('       M2 room tasks %4d (+%d unrepresentable)  target hit %.3f  distractor rejected %.3f (%d)  clean %.3f' % (
                g('m2_n'), g('m2_unrep'), g('m2_target_hit') / max(g('m2_n'), 1), g('m2_d_rejected') / max(g('m2_d'), 1), g('m2_d'),
                g('m2_clean') / max(g('m2_n'), 1)))
        out.append('  confusion (label -> pred, single labels, top 15): ' + ', '.join(
            '%s->%s %d' % (k[0], k[1], n) for k, n in conf[v].most_common(15)))
    out.append('regions with labels not in KB: ' + str(dict(unrep)))
    t1 = sum(res['O1'][('test', 'correct')] for _ in [0]) / max(res['O1'][('test', 'with_evidence')], 1)
    hit = res['O1'][('test', 'm2_target_hit')] / max(res['O1'][('test', 'm2_n')], 1)
    out.append('GATE (pre-registered): M1 O1 test >= 0.70 and M2 target hit O1 test >= 0.80 -> %s (M1 %.3f, hit %.3f)' % (
        'PASS' if t1 >= 0.70 and hit >= 0.80 else 'FAIL', t1, hit))
    txt = '\n'.join(out); print(txt)
    open(a.out + '/REPORT.txt', 'w').write(txt + '\n')
    with open(a.out + '/regions_O1.jsonl', 'w') as fo:
        for r in rows: fo.write(json.dumps(r) + '\n')


if __name__ == '__main__':
    main()
