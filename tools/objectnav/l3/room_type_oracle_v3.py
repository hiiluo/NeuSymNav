"""P2a'' room-type oracle v3 on MP3D (EVALUATOR-ONLY). Pre-registered in docs/objectnav/journal/L3-sequential.md
("Bản đăng ký trước P2a''", approved by the user 30/11, primary config WITHOUT E0; E0 = reported ablation only).
Values below are FROZEN before the single eval read. Do not tune on eval.

Systems scored on the same MP3D regions and the same simulated M2 task set:
  P2a     : argmax of KB v2 LLR sum (taxonomy-v1 names), accept the argmax only.
  v2      : frozen room_type_oracle_v2 (s_rel, s_geom, B, TAU reused verbatim), taxonomy-v1 names only, accept P>=TAU.
  v3      : P = sigmoid(b + sum_unique w+ + sum R + sum G - sum E); accept P>=0.50, defer 0.10<=P<0.50, reject P<0.10.
  v3+E0   : v3 plus E0 (reject t if positive support for t is 0 and some t'!=t has P>=0.80). Ablation only.

  .venv/bin/python -I tools/objectnav/l3/room_type_oracle_v3.py --split train|eval \
      --splits configs/objectnav/splits/mp3d-benchmark.json --zips ~/dl/mp3d/house_segmentations/v1/scans \
      --kb configs/objectnav/kb/nssearch-kb-v2.json --taxonomy configs/taxonomy-v1.json \
      --alias configs/objectnav/l3/room-alias-v1.json --out runs/objectnav/l3-room-type-oracle-v3
"""
import argparse, collections as C, json, math, os, sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mp3d_house as M  # noqa: E402
import room_type_oracle_v2 as V2  # noqa: E402
from region_footprint import STRUCT as FP_STRUCT  # noqa: E402

# ---- frozen pre-registered values (v3) ----
B = math.log(1 / 7)
EPS_OBJ = 0.05
TAU_A, TAU_R = 0.50, 0.10
E0_P = 0.80
REL = dict(office_desk_chair=2.0, office_device=1.0, dining_table_chairs=3.0, util_washer_dryer=1.5, util_dryer_only=1.5)
D_DESK_CHAIR, D_DESK_DEV, D_TABLE_CHAIR, D_WASH_DRY = 1.0, 1.5, 1.2, 1.5
G_ELONG, G_KBDENS, G_STAIRS, G_OPEN = (1.8, 1.0), (0.05, 1.0), 1.5, (30.0, 1.3, -0.5)
EXCL = [  # (name, trigger KB labels, penalised functions, eta)
    ('E1_bed', {'bed'}, ('office', 'living_room', 'dining_room', 'kitchen'), 2.0),
    ('E2_toilet_bath', {'toilet', 'bathtub'}, ('kitchen', 'dining_room', 'living_room', 'office'), 2.0),
    ('E3_bath_utility', {'toilet', 'bathtub'}, ('utility',), 1.0),
    ('E4_kitchen_appl', {'fridge', 'oven', 'dishwasher'}, ('bedroom', 'bathroom'), 2.0),
]
OFFICE_DEV = {'computer monitor', 'laptop', 'printer'}
FUNC = {'a': 'bathroom', 't': 'bathroom', 'b': 'bedroom', 'k': 'kitchen', 'l': 'living_room', 'f': 'living_room',
        'v': 'living_room', 'd': 'dining_room', 'D': 'dining_room', 'o': 'office', 'h': 'hallway', 'e': 'hallway',
        's': 'hallway', 'j': 'utility'}
V2_STRUCT = set(FP_STRUCT) | {'remove', 'delete'}


def head(n):
    w = n.split()
    return w[-1] if w else ''


sig = lambda x: 1 / (1 + math.exp(-x))


def ece10(pairs):
    if not pairs: return float('nan')
    p = np.array([x for x, _ in pairs]); y = np.array([v for _, v in pairs], float); b = np.minimum((p * 10).astype(int), 9)
    return float(sum(abs(p[b == k].mean() - y[b == k].mean()) * (b == k).sum() for k in range(10) if (b == k).any()) / len(p))


def main():
    ap = argparse.ArgumentParser()
    for k in ('splits', 'zips', 'kb', 'taxonomy', 'alias', 'out'):
        ap.add_argument('--' + k, required=True)
    ap.add_argument('--split', required=True, choices=('train', 'eval'))
    a = ap.parse_args()
    scans = json.load(open(a.splits))[a.split]
    kb = json.load(open(a.kb)); types = list(kb['room_prompts'])
    llr = {}
    for lab, v in kb['object_room'].items():
        if lab.startswith('_'): continue
        p = [float(v[t]) for t in types]; m = sum(p) / len(p)
        llr[lab] = [math.log((x + EPS_OBJ) / (m + EPS_OBJ)) for x in p]
    wpos = {l: [max(0.0, x) for x in v] for l, v in llr.items()}
    tax = json.load(open(a.taxonomy)); cats = set(tax['categories']); talias = tax['aliases']
    al = json.load(open(a.alias)); to_kb = al['to_kb']; rn = al['rule_names']
    v2_label = lambda n: next((c for c in (n, talias.get(n)) if c and c in cats and c in llr), None)

    def v3_label(n):
        w = n.split()
        for c in (n, ' '.join(w[-2:]), head(n)):
            if not c: continue
            for x in (c, talias.get(c), to_kb.get(c)):
                if x and x in llr: return x
        return None

    systems = ('P2a', 'v2', 'v3', 'v3+E0')
    R = {s: C.Counter() for s in systems}; ece = {s: [] for s in ('v2', 'v3')}
    per_t = {s: C.Counter() for s in systems}; fire = C.Counter(); rows = []
    zips = {s: os.path.join(os.path.expanduser(a.zips), s, 'house_segmentations.zip') for s in scans}
    missing = [s for s, z in zips.items() if not os.path.exists(z)]
    assert not missing, 'missing scans: %s' % missing
    for s in scans:
        h = M.parse(zips[s]); by_r = C.defaultdict(list)
        for o in h['objects']: by_r[o['region']].append(o)
        dec = {sy: {} for sy in systems}; reg_labels = {}; reg_func = {}
        for rid, r in h['regions'].items():
            func = FUNC.get(r['label']); reg_func[rid] = func
            objs = by_r[rid]; sh = M.polygon_shape(r['polygons'])
            cen = {o['idx']: o['center'][:2] for o in objs}
            names = [o['raw'] for o in objs]
            # ---------- P2a and v2 (frozen code paths) ----------
            labs2 = [l for l in (v2_label(n) for n in names) if l]
            so = [sum(llr[l][i] for l in labs2) for i in range(len(types))]
            fp = None
            if sh:
                furn = [n for n in names if n not in V2_STRUCT]
                fp = dict(has_floor=True, area=sh['area'], elong=sh['elong'], furn_density=len(furn) / max(sh['area'], 0.1))
            sr, fr2 = V2.s_rel([(o['idx'], o['raw']) for o in objs], cen, types)
            sg, fg2 = V2.s_geom(fp, len(labs2))
            sc2 = [so[i] + sr[t] + (sg if t == 'hallway' else 0) for i, t in enumerate(types)]
            P2 = [sig(V2.B + x) for x in sc2]
            top = types[int(np.argmax(so))] if labs2 else None
            dec['P2a'][rid] = {t: ('A' if t == top else 'R') for t in types}
            dec['v2'][rid] = {t: ('A' if p >= V2.TAU else 'R') for t, p in zip(types, P2)}
            ev = dict(P2a=bool(labs2), v2=bool(labs2) or any(sr.values()) or sg != 0)
            sco = dict(P2a=so, v2=sc2)
            # ---------- v3 ----------
            labs3 = {l for l in (v3_label(n) for n in names) if l}
            reg_labels[rid] = labs3
            pos = [sum(wpos[l][i] for l in labs3) for i in range(len(types))]
            rel = dict.fromkeys(types, 0.0); fired = []
            chairs = [o for o in objs if head(o['raw']) in rn['chair_head_nouns']]
            desks = [o for o in objs if head(o['raw']) in rn['desk_head_nouns']]
            devs = [o for o in objs if v3_label(o['raw']) in OFFICE_DEV]
            tables = [o for o in objs if o['raw'] in rn['dining_table_exact']]
            wash = [o for o in objs if o['raw'] in rn['washer_exact']]
            dry = [o for o in objs if o['raw'] in rn['dryer_exact']]
            d = lambda x, y: math.dist(cen[x['idx']], cen[y['idx']])
            if any(d(k, c) <= D_DESK_CHAIR for k in desks for c in chairs):
                rel['office'] += REL['office_desk_chair']; fired.append('office_desk_chair')
                if any(d(k, v) <= D_DESK_DEV for k in desks for v in devs):
                    rel['office'] += REL['office_device']; fired.append('office_device')
            if any(sum(d(t, c) <= D_TABLE_CHAIR for c in chairs) >= 3 for t in tables):
                rel['dining_room'] += REL['dining_table_chairs']; fired.append('dining_table_chairs')
            if wash and any(d(w, y) <= D_WASH_DRY for w in wash for y in dry):
                rel['utility'] += REL['util_washer_dryer']; fired.append('util_washer_dryer')
            elif dry and not wash:
                rel['utility'] += REL['util_dryer_only']; fired.append('util_dryer_only')
            g = 0.0
            if sh:
                if sh['elong'] >= G_ELONG[0]: g += G_ELONG[1]; fired.append('g_elong')
                if len(labs3) / max(sh['area'], 1.0) < G_KBDENS[0]: g += G_KBDENS[1]; fired.append('g_kbdens')
                if sh['area'] > G_OPEN[0] and sh['elong'] < G_OPEN[1]: g += G_OPEN[2]; fired.append('g_open')
            if any('stair' in o['raw'] or o['mpcat40'] == 'stairs' for o in objs): g += G_STAIRS; fired.append('g_stairs')
            neg = dict.fromkeys(types, 0.0)
            for name, trig, funcs, eta in EXCL:
                if labs3 & trig:
                    fired.append(name)
                    for t in funcs: neg[t] += eta
            support = [pos[i] + rel[t] + (max(g, 0.0) if t == 'hallway' else 0.0) for i, t in enumerate(types)]
            sc3 = [pos[i] + rel[t] + (g if t == 'hallway' else 0.0) - neg[t] for i, t in enumerate(types)]
            P3 = [sig(B + x) for x in sc3]
            tri = lambda p: 'A' if p >= TAU_A else ('D' if p >= TAU_R else 'R')
            dec['v3'][rid] = {t: tri(p) for t, p in zip(types, P3)}
            e0 = dict(dec['v3'][rid])
            for i, t in enumerate(types):
                if support[i] == 0 and any(P3[j] >= E0_P for j in range(len(types)) if j != i): e0[t] = 'R'
            dec['v3+E0'][rid] = e0
            ev['v3'] = ev['v3+E0'] = bool(labs3) or any(rel.values()) or g != 0 or any(neg.values())
            sco['v3'] = sco['v3+E0'] = sc3
            fire.update(fired)
            # ---------- M1, ECE ----------
            if func is None:
                for sy in systems: R[sy]['other_n'] += 1; R[sy]['other_accept_any'] += any(v == 'A' for v in dec[sy][rid].values())
            else:
                for sy in systems:
                    R[sy]['n'] += 1
                    if ev[sy]:
                        R[sy]['we'] += 1; R[sy]['top1'] += types[int(np.argmax(sco[sy]))] == func
                ece['v2'] += [(p, t == func) for t, p in zip(types, P2)]
                ece['v3'] += [(p, t == func) for t, p in zip(types, P3)]
            rows.append(dict(scan=s, region=rid, label=r['label'], func=func, kb=sorted(labs3), fired=fired,
                             P3={t: round(p, 3) for t, p in zip(types, P3)}, v3=dec['v3'][rid], v2=dec['v2'][rid]))
        # ---------- simulated M2 (same task set for every system) ----------
        regs_with = C.defaultdict(set)
        for rid, ls in reg_labels.items():
            for l in ls: regs_with[l].add(rid)
        for X, rs in regs_with.items():
            if len(rs) < 2: continue
            for T in types:
                tg = {r for r in rs if reg_func[r] == T}
                if not tg: continue
                ds = rs - tg
                for sy in systems:
                    dd = dec[sy]; k = R[sy]
                    k['m2_n'] += 1; k['targets'] += len(tg); k['d'] += len(ds)
                    k['hit'] += any(dd[r][T] == 'A' for r in tg)
                    k['hit_or_defer'] += any(dd[r][T] in 'AD' for r in tg)
                    k['cost'] += sum(dd[r][T] == 'R' for r in tg)
                    k['t_defer'] += sum(dd[r][T] == 'D' for r in tg)
                    k['d_acc'] += sum(dd[r][T] == 'A' for r in ds)
                    k['d_rej'] += sum(dd[r][T] == 'R' for r in ds)
                    k['d_defer'] += sum(dd[r][T] == 'D' for r in ds)
                    per_t[sy][(T, 'n')] += 1; per_t[sy][(T, 'hit')] += any(dd[r][T] == 'A' for r in tg)
                    per_t[sy][(T, 'cost')] += sum(dd[r][T] == 'R' for r in tg)
    os.makedirs(a.out, exist_ok=True)
    q = lambda sy, x, y: R[sy][x] / max(R[sy][y], 1)
    out = ['P2a\'\' room-type oracle v3 on MP3D split=%s (%d scans), pre-registered frozen values; primary = v3 (no E0)' % (a.split, len(scans)),
           'b=%.3f tau_a=%.2f tau_r=%.2f ; v2 B=%.3f TAU=%.2f' % (B, TAU_A, TAU_R, V2.B, V2.TAU)]
    for sy in systems:
        out.append('%-6s M1 top-1 %.3f (%d with evidence / %d)  M2 tasks %d  hit %.3f  hit-or-defer %.3f  cost %.3f/task (of %.2f targets)'
                   '  target defer %.3f  distractor: acc %.3f rej %.3f defer %.3f  other-regions accepted-any %.3f' % (
                       sy, q(sy, 'top1', 'we'), R[sy]['we'], R[sy]['n'], R[sy]['m2_n'], q(sy, 'hit', 'm2_n'),
                       q(sy, 'hit_or_defer', 'm2_n'), q(sy, 'cost', 'm2_n'), q(sy, 'targets', 'm2_n'), q(sy, 't_defer', 'targets'),
                       q(sy, 'd_acc', 'd'), q(sy, 'd_rej', 'd'), q(sy, 'd_defer', 'd'), q(sy, 'other_accept_any', 'other_n')))
    for sy in systems:
        out.append('  %-6s by function (hit, cost/task, n): ' % sy + ', '.join(
            '%s %.2f %.2f %d' % (t, per_t[sy][(t, 'hit')] / max(per_t[sy][(t, 'n')], 1), per_t[sy][(t, 'cost')] / max(per_t[sy][(t, 'n')], 1),
                                per_t[sy][(t, 'n')]) for t in types))
    E = {k: ece10(v) for k, v in ece.items()}
    out.append('ECE (10 bins, region x function, mapped regions): v2 %.3f  v3 %.3f' % (E['v2'], E['v3']))
    out.append('rules fired (regions): %s' % dict(fire.most_common()))
    c2, c3 = q('v2', 'cost', 'm2_n'), q('v3', 'cost', 'm2_n'); h2, h3 = q('v2', 'hit', 'm2_n'), q('v3', 'hit', 'm2_n')
    a2, a3 = q('v2', 'd_acc', 'd'), q('v3', 'd_acc', 'd'); m2, m3 = q('v2', 'top1', 'we'), q('v3', 'top1', 'we')
    gates = [('G-cost', c3 <= 0.5 * c2, 'cost %.3f <= 0.5 x %.3f' % (c3, c2)),
             ('G-hit', h3 >= h2 - 0.02, 'hit %.3f >= %.3f - 0.02' % (h3, h2)),
             ('G-dist', a3 <= a2 + 0.05, 'distractor acc %.3f <= %.3f + 0.05' % (a3, a2)),
             ('G-M1', m3 >= m2 - 0.02, 'M1 %.3f >= %.3f - 0.02' % (m3, m2)),
             ('G-ECE', E['v3'] <= 0.10, 'ECE %.3f <= 0.10' % E['v3'])]
    out.append('GATES (%s%s): ' % (a.split, '' if a.split == 'eval' else ', DRY RUN on design data - not a gate') +
               ' ; '.join('%s %s -> %s' % (n, d, 'PASS' if ok else 'FAIL') for n, ok, d in gates) +
               ' ; OVERALL %s' % ('PASS' if all(ok for _, ok, _ in gates) else 'FAIL'))
    txt = '\n'.join(out); print(txt)
    open(a.out + '/REPORT_%s.txt' % a.split, 'w').write(txt + '\n')
    with open(a.out + '/regions_%s.jsonl' % a.split, 'w') as fo:
        for r in rows: fo.write(json.dumps(r) + '\n')


if __name__ == '__main__':
    main()
