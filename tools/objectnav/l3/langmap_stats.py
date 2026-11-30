"""Offline LangMap data checks for L3 (P1 gates B1, D1, D3 + vocab/sizes). Reads JSON only. EVALUATOR-ONLY data."""
import collections as C, glob, gzip, json, os, re, sys

ROOT = os.path.expanduser('~/dl/langmap')
TAX, DEV = sys.argv[1], sys.argv[2]
tax = json.load(open(TAX)); cats = set(tax['categories']); alias = tax['aliases']
dev = set(json.load(open(DEV))['dev_scenes'])
excl = set(re.findall(r'"(\d{5}-\w+_\w+_\d+)"', open(ROOT + '/README.hf.md').read()))
L1 = {'chair', 'bed', 'plant', 'toilet', 'tv', 'sofa', 'couch', 'tv_monitor', 'television', 'potted plant'}

def in_tax(c):
    c = c.lower().strip()
    return c in cats or alias.get(c) in cats

FLOOR = 1.0
tot = C.Counter(); taxok = C.Counter(); room_cats = C.Counter(); region_cats = C.Counter()
b1 = C.Counter(); reg = C.Counter(); seq = C.Counter(); lvlmix = C.Counter(); seqtax = C.Counter()
cat_freq = C.Counter(); per_split = C.Counter()
for f in sorted(glob.glob(ROOT + '/annotations/*.json.gz')):
    scene_full = os.path.basename(f)[:-8]; scene = scene_full.split('-')[1]
    split = 'dev' if scene in dev else 'test'
    d = json.load(gzip.open(f))
    goals = {g['object_id']: g for g in d['goals']}
    regions = d['region_annotation']
    objlvl = {}
    for e in d['episodes_by_object_level']:
        objlvl.setdefault(e['object_category'], set()).update(e['target_object_ids'])
    def cat_of(e):
        return e.get('object_category') or goals[e['target_object_ids'][0]]['object_category']
    def floors(ids):
        ys = []
        for i in ids:
            vps = goals[i]['view_points']
            ys += [vp['agent_state']['position'][1] for vp in vps] or [goals[i]['position'][1]]
        return ys
    for lvl in ('object', 'room', 'region', 'instance'):
        for e in d['episodes_by_%s_level' % lvl]:
            tid = '%s_%s_%d' % (scene_full, lvl, e['episode_id'])
            if tid in excl: continue
            c = cat_of(e); ok = in_tax(c)
            tot[lvl] += 1; taxok[lvl] += ok; per_split[(split, lvl)] += 1; cat_freq[c] += 1
            if lvl == 'room':
                room_cats[e['room_name']] += 1
            if lvl in ('room', 'region'):
                allc = objlvl.get(c, set()) | set(e['target_object_ids'])
                n_t, n_all = len(e['target_object_ids']), len(allc)
                b1[(lvl, 'n')] += 1; b1[(lvl, 'distractor')] += n_all > n_t
                b1[(lvl, 'n_tax')] += ok; b1[(lvl, 'distractor_tax')] += ok and n_all > n_t
                b1[(lvl, 'sum_frac_target')] += n_t / n_all
            if lvl == 'region':
                rc = regions[e['region_id']]['region_category']; region_cats[rc] += 1
                same = [r for r, v in regions.items() if v['region_category'] == rc]
                # other same-type regions that also contain an instance of category c
                rid_of = lambda i: goals[i]['annot_region_id'] if i in goals else None
                other = {rid_of(i) for i in objlvl.get(c, set())} - {e['region_id'], None}
                reg['n'] += 1; reg['same_type_regions>=2'] += len(same) >= 2
                reg['c_in_other_same_type_region'] += len(other & set(same)) > 0
    # sequences
    for e in d['episode_by_sequence']:
        seq['n'] += 1; seq['split_' + split] += 1
        prev = [e['start_position'][1]]
        cross = 0; alltax = True
        for k, (lvl, idx) in enumerate(e['task_sequence']):
            se = d['episodes_by_%s_level' % lvl][idx]
            lvlmix[lvl] += 1
            c = cat_of(se); alltax &= in_tax(c)
            ys = floors(se['target_object_ids'])
            if ys and min(abs(y - p) for y in ys for p in prev) > FLOOR:
                cross += 1
            prev = ys or prev
        seq['subtasks'] += len(e['task_sequence']); seq['cross_floor_subtasks'] += cross
        seq['episodes_with_cross'] += cross > 0; seqtax['all_in_tax'] += alltax

print('== tasks (excluding %d excluded ids)' % len(excl))
for lvl in ('object', 'room', 'region', 'instance'):
    print('  %-8s n=%5d  category in 59-class taxonomy: %5d (%.1f%%)  dev=%d test=%d' % (
        lvl, tot[lvl], taxok[lvl], 100 * taxok[lvl] / tot[lvl], per_split[('dev', lvl)], per_split[('test', lvl)]))
print('  distinct categories:', len(cat_freq), ' in taxonomy:', sum(1 for c in cat_freq if in_tax(c)))
print('  top categories:', cat_freq.most_common(25))
print('  tasks with L1 six categories:', sum(v for c, v in cat_freq.items() if c.lower() in L1))
print('== B1: same-category instance outside the valid target set')
for lvl in ('room', 'region'):
    n = b1[(lvl, 'n')]
    print('  %-6s %4d/%4d (%.1f%%) have a distractor;  in-taxonomy %d/%d;  mean target share %.2f' % (
        lvl, b1[(lvl, 'distractor')], n, 100 * b1[(lvl, 'distractor')] / n, b1[(lvl, 'distractor_tax')], b1[(lvl, 'n_tax')],
        b1[(lvl, 'sum_frac_target')] / n))
print('  region tasks: scene has >=2 regions of that type: %d/%d; category also in another same-type region: %d/%d' % (
    reg['same_type_regions>=2'], reg['n'], reg['c_in_other_same_type_region'], reg['n']))
print('== room names (room level):', room_cats.most_common(20))
print('== region categories (region level):', region_cats.most_common(20))
print('== D3/B2 sequences:', dict(seq), ' level mix:', dict(lvlmix), ' sequences fully in taxonomy:', seqtax['all_in_tax'])
