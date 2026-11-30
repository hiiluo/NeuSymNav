"""POST-HOC diagnosis of P2a' (oracle v2) errors. EVALUATOR-ONLY. Not a gate; nothing here may be used to tune v2 on
the same data. Reuses the frozen scoring of room_type_oracle_v2.py and its object_centres.json cache.

Writes <out>/diag_regions.jsonl (per region: label, P per function, terms, rules, objects) and prints:
  cost and distractor acceptance broken down by commanded room type; for missed target regions, what pulled them away.

  .venv/bin/python -I tools/objectnav/l3/room_type_oracle_v2_diag.py <same args as room_type_oracle_v2.py>
"""
import argparse, collections as C, csv, glob, gzip, json, math, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import room_type_oracle_v2 as V  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    for k in ('kb', 'taxonomy', 'dev', 'langmap', 'hm3d_val', 'footprint', 'out'):
        ap.add_argument('--' + k.replace('_', '-'), required=True)
    a = ap.parse_args()
    kb = json.load(open(a.kb)); types = list(kb['room_prompts'])
    llr = {}
    for lab, v in kb['object_room'].items():
        if lab.startswith('_'): continue
        p = [float(v[t]) for t in types]; m = sum(p) / len(p)
        llr[lab] = [math.log((x + V.EPS_OBJ) / (m + V.EPS_OBJ)) for x in p]
    tax = json.load(open(a.taxonomy)); cats = set(tax['categories']); alias = tax['aliases']
    to_label = lambda n: next((c for c in (n, alias.get(n)) if c and c in cats and c in llr), None)
    dev = set(json.load(open(a.dev))['dev_scenes']); root = os.path.expanduser(a.langmap)
    excl = set(re.findall(r'"(\d{5}-\w+_\w+_\d+)"', open(root + '/README.hf.md').read()))
    fps = {(r['scene'], r['region']): r for r in map(json.loads, open(a.footprint))}
    cache = json.load(open(a.out + '/object_centres.json'))
    reg = {}; tasks = []
    for f in sorted(glob.glob(root + '/annotations/*.json.gz')):
        sf = os.path.basename(f)[:-8]; scene = sf.split('-')[1]; split = 'dev' if scene in dev else 'test'
        d = json.load(gzip.open(f)); sem = {}
        for line in open('%s/%s/%s.semantic.txt' % (a.hm3d_val, sf, scene)).read().splitlines()[1:]:
            p = next(csv.reader([line])); sem[int(p[0])] = (p[2].lower().strip(), int(p[3]))
        cen = {int(k): v for k, v in cache[sf].items()}
        objs_in = C.defaultdict(list)
        for o, (n, r) in sem.items(): objs_in['region_%d' % r].append((o, n))
        for rid, ra in d['region_annotation'].items():
            objs = objs_in.get(rid, []); labs = [l for l in (to_label(n) for _, n in objs) if l]
            so = [sum(llr[l][i] for l in labs) for i in range(len(types))]
            sr, fr = V.s_rel(objs, cen, types); fp = fps.get((sf, rid)); sg, fg = V.s_geom(fp, len(labs))
            sc = [so[i] + sr[t] + (sg if t == 'hallway' else 0) for i, t in enumerate(types)]
            P = {t: 1 / (1 + math.exp(-(V.B + x))) for t, x in zip(types, sc)}
            contrib = C.Counter()
            for l in labs:
                for i, t in enumerate(types): contrib[(t, l)] += llr[l][i]
            reg[(sf, rid)] = dict(scene=sf, split=split, region=rid, label=ra['region_category'],
                                  ok=sorted(V.kb_types(ra['region_category'])), P={t: round(p, 3) for t, p in P.items()},
                                  S_obj=dict(zip(types, [round(x, 2) for x in so])), S_rel={t: x for t, x in sr.items() if x},
                                  S_geom=round(sg, 2), rel=fr, geom=fg, n_kb=len(labs), kb_labels=C.Counter(labs),
                                  has_floor=bool(fp and fp.get('has_floor')),
                                  fp={k: fp.get(k) for k in ('area', 'elong', 'furn_density', 'width_med')} if fp and fp.get('has_floor') else None,
                                  names=C.Counter(n for _, n in objs), contrib=contrib)
        objlvl = {}
        for e in d['episodes_by_object_level']:
            objlvl.setdefault(e['object_category'], set()).update(e['target_object_ids'])
        reg_of = lambda oid, sf=sf, sem=sem: (sf, 'region_%d' % sem[int(oid.rsplit('_', 1)[1])][1])
        for e in d['episodes_by_room_level']:
            if '%s_room_%d' % (sf, e['episode_id']) in excl: continue
            ok = V.kb_types(e['room_name'])
            if not ok: continue
            T = set(e['target_object_ids']); D = objlvl.get(e['object_category'], set()) - T
            tasks.append(dict(split=split, room=e['room_name'], ok=ok, cat=e['object_category'],
                              T=[reg_of(o) for o in T], D=[reg_of(o) for o in D]))
    acc = lambda k, ok: any(reg[k]['P'][t] >= V.TAU for t in ok)
    for split in ('dev', 'test'):
        ts = [t for t in tasks if t['split'] == split]
        print('==== %s: %d room tasks' % (split, len(ts)))
        by = C.defaultdict(lambda: C.Counter())
        for t in ts:
            b = by[t['room']]; b['n'] += 1
            b['cost'] += sum(not acc(k, t['ok']) for k in t['T']); b['targets'] += len(t['T'])
            b['miss_all'] += not any(acc(k, t['ok']) for k in t['T'])
            b['d'] += len(t['D']); b['d_acc'] += sum(acc(k, t['ok']) for k in t['D'])
        tot_cost = sum(b['cost'] for b in by.values()); tot_dacc = sum(b['d_acc'] for b in by.values())
        print('  %-30s %5s %7s %9s %8s %7s %9s' % ('commanded room', 'tasks', 'cost', 'cost/task', 'share', 'miss', 'd-acc sh'))
        for room, b in sorted(by.items(), key=lambda kv: -kv[1]['cost']):
            print('  %-30s %5d %7d %9.2f %7.1f%% %6.2f %8.1f%%' % (room, b['n'], b['cost'], b['cost'] / b['n'], 100 * b['cost'] / max(tot_cost, 1),
                  b['miss_all'] / b['n'], 100 * b['d_acc'] / max(tot_dacc, 1)))
        # unique missed target regions, by commanded type: what wins instead, which rule state
        miss = C.defaultdict(set); dacc = C.defaultdict(set)
        for t in ts:
            for k in t['T']:
                if not acc(k, t['ok']): miss[t['room']].add(k)
            for k in t['D']:
                if acc(k, t['ok']): dacc[t['room']].add(k)
        for room in ('Hall', 'Office', 'Laundry room', 'Dining room', 'Bathroom', 'Kitchen'):
            ks = miss.get(room, set())
            if not ks: continue
            want = V.ROOM_MAP[room]
            print('  -- missed %s target regions: %d unique' % (room, len(ks)))
            win = C.Counter(max(reg[k]['P'], key=reg[k]['P'].get) if max(reg[k]['P'].values()) >= V.TAU else 'unknown' for k in ks)
            print('     region label:', dict(C.Counter(reg[k]['label'] for k in ks)))
            print('     top function instead:', dict(win))
            print('     P(want) median %.2f; S_obj(want) median %.2f; n_kb median %d; no footprint %d' % (
                sorted(reg[k]['P'][want] for k in ks)[len(ks) // 2], sorted(reg[k]['S_obj'][want] for k in ks)[len(ks) // 2],
                sorted(reg[k]['n_kb'] for k in ks)[len(ks) // 2], sum(not reg[k]['has_floor'] for k in ks)))
            print('     rules fired:', dict(C.Counter(x for k in ks for x in reg[k]['rel'] + ['g_' + g for g in reg[k]['geom']])))
            neg = C.Counter()
            for k in ks:
                for (t, l), v in reg[k]['contrib'].items():
                    if t == want and v < 0: neg[l] += v
            print('     KB labels pushing P(want) down (sum LLR):', ', '.join('%s %.1f' % kv for kv in sorted(neg.items(), key=lambda kv: kv[1])[:8]))
            key = {'Office': r'desk|chair|computer|monitor|laptop|printer|bed|bookcase|shelf|sofa',
                   'Laundry room': r'wash|dry|laundry|sink|toilet|bathtub|towel|cabinet|iron',
                   'Hall': r'.', 'Dining room': r'table|chair|bench', 'Bathroom': r'.', 'Kitchen': r'.'}[room]
            nm = C.Counter()
            for k in ks:
                for n in reg[k]['names']:
                    if re.search(key, n): nm[n] += 1
            print('     regions containing (name: #regions):', ', '.join('%s:%d' % kv for kv in nm.most_common(14)))
            if room == 'Hall':
                fs = [reg[k]['fp'] for k in ks if reg[k]['fp']]
                print('     hall geom: elong>=1.8 %d, fdens<1.5 %d, n_kb==0 %d of %d with footprint' % (
                    sum(f['elong'] >= 1.8 for f in fs), sum(f['furn_density'] < 1.5 for f in fs),
                    sum(reg[k]['n_kb'] == 0 for k in ks if reg[k]['fp']), len(fs)))
        print('  -- distractor regions wrongly accepted, by commanded room (unique regions; their label):')
        for room, ks in sorted(dacc.items(), key=lambda kv: -len(kv[1])):
            print('     %-26s %3d  %s' % (room, len(ks), dict(C.Counter(reg[k]['label'] for k in ks).most_common(5))))
    with open(a.out + '/diag_regions.jsonl', 'w') as fo:
        for r in reg.values():
            r = dict(r); r.pop('contrib'); r['names'] = dict(r['names']); r['kb_labels'] = dict(r['kb_labels'])
            fo.write(json.dumps(r) + '\n')


if __name__ == '__main__':
    main()
