#!/usr/bin/env python3
"""Where does the waste inside the target room and after the closest approach go? (EVALUATOR-ONLY, offline, descriptive;
journal L3-sequential 03/12 night, user: "làm 1 sau đó 2").

For the successful episodes of a run, every step of spl_breakdown.py (<run>/SPL_BREAKDOWN.jsonl) in phases in_T_search or
after_closest gets one category, from the policy events (state + target cid per step) and the final (stopping) candidate:
  search_unseen   final candidate not seen yet (step < its first_frame)
  seen_idle       final candidate seen, policy explores (not pursuing it), no rejection of it yet
  other_cand      policy approaches / faces / verifies another candidate
  pursue_final    policy approaches / faces / verifies the final candidate
  after_reject    final candidate was rejected (in_room predicate / unconfirmed ...) and the policy explores before it
                  comes back (settle / revival)
Waste = moved - geodesic progress (spl_breakdown). SPL upper bound per category = L - W_c (not re-simulated).

  python3 -I tools/objectnav/l3/in_target_waste_diag.py --run runs/objectnav/l3-nsadj-dev40 \
      --out runs/objectnav/l3-nsadj-dev40/IN_TARGET_WASTE
"""
import argparse, collections as C, json
from pathlib import Path

import numpy as np

CATS = ('search_unseen', 'seen_idle', 'other_cand', 'pursue_final', 'after_reject')
PURSUE = ('APPROACH', 'FACE', 'VERIFY', 'STOPPED')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--run', required=True); ap.add_argument('--out', required=True)
    a = ap.parse_args()
    run = Path(a.run)
    brk = {json.loads(l)['uid']: json.loads(l) for l in open(run / 'SPL_BREAKDOWN.jsonl')}
    outc = {json.loads(l)['uid']: json.loads(l) for l in open(run / 'score-0.25m-outcomes.jsonl')}
    W = {ph: C.Counter() for ph in ('in_T_search', 'after_closest')}; NE = {ph: C.Counter() for ph in W}
    per, notes_rej = [], C.Counter()
    for line in open(run / 'trajectories.jsonl'):
        t = json.loads(line); u = t['uid']; b = brk.get(u)
        if not b or not b['success']:
            continue
        pol = t['diagnostics']['policy']; fin = (pol.get('stop') or {}).get('cid')
        cand = {c['cid']: c for c in pol.get('candidates', [])}
        first_seen = int(cand[fin]['first_frame']) if fin in cand else None
        ev = sorted(pol['events'], key=lambda e: e['step'])
        rej_list = list((pol.get('find') or {}).get('result', {}).get('rejected') or [])
        rej_steps = [e['step'] for e in ev if e['state'] == 'EXPLORE' and e['note'].startswith('reject')]
        first_rej_fin = None
        for (gid, why), s in zip(rej_list, rej_steps):
            if str(gid).lstrip('g') == str(fin) and first_rej_fin is None:
                first_rej_fin = s; notes_rej[why.split(':')[0]] += 1
        cur = ('SPIN', None); j = 0; ep = C.Counter()
        for x in b['steps']:
            while j < len(ev) and ev[j]['step'] <= x['t']:
                cur = (ev[j]['state'], ev[j]['target']); j += 1
            if x['phase'] not in W:
                continue
            if cur[0] in PURSUE and cur[1] is not None and cur[1] != fin:
                cat = 'other_cand'
            elif cur[0] in PURSUE and cur[1] == fin:
                cat = 'pursue_final'
            elif first_seen is None or x['t'] < first_seen:
                cat = 'search_unseen'
            elif first_rej_fin is not None and x['t'] >= first_rej_fin:
                cat = 'after_reject'
            else:
                cat = 'seen_idle'
            W[x['phase']][cat] += x['w']; ep[(x['phase'], cat)] += x['w']
        for ph in W:
            NE[ph].update({c for (p_, c), v in ep.items() if p_ == ph and v > 0.5})
        per.append(dict(uid=u.split('dev/')[-1], L=b['L'], d0=outc[u]['dtg_start_m'], t_entry=b['t_entry'], k_min=b['k_min'],
                        stop=t['steps'], fin=fin, first_seen=first_seen, first_rej_fin=first_rej_fin,
                        w={'%s/%s' % k: round(v, 2) for k, v in ep.items()}))
    L = ['In-target / after-closest waste (evaluator-only), run %s, %d successful episodes' % (run.name, len(per))]
    tot = {ph: sum(W[ph].values()) for ph in W}
    for ph in W:
        L.append('== %s: waste %.1f m' % (ph, tot[ph]))
        for c in CATS:
            L.append('  %-14s %6.1f m (%3.0f %%, %2d ep)' % (c, W[ph][c], 100 * W[ph][c] / max(tot[ph], 1e-9), NE[ph][c]))
    spl = lambda r, cut=0.0: r['d0'] / max(r['d0'], r['L'] - cut)
    base = np.mean([spl(r) for r in per])
    L.append('SPL over these %.3f; upper bound if a category were removed (both phases):' % base)
    for c in CATS:
        v = np.mean([spl(r, r['w'].get('in_T_search/' + c, 0) + r['w'].get('after_closest/' + c, 0)) for r in per])
        L.append('  - %-14s SPL %.3f (%+.3f)' % (c, v, v - base))
    L.append('rejections of the final candidate before its stop: %s' % dict(notes_rej))
    L.append('per episode: entry / first seen of the final cand / first rejection of it / closest / stop | largest categories')
    for r in sorted(per, key=lambda r: -sum(r['w'].values())):
        top = sorted(r['w'].items(), key=lambda kv: -kv[1])[:3]
        L.append('  %-24s entry %4s seen %4s rej %4s kmin %3d stop %3d | %s' % (
            r['uid'], r['t_entry'], r['first_seen'], r['first_rej_fin'], r['k_min'], r['stop'],
            ', '.join('%s %.1f' % kv for kv in top if kv[1] > 0.5)))
    txt = '\n'.join(L); print(txt); Path(a.out + '.txt').write_text(txt + '\n')
    with open(a.out + '.jsonl', 'w') as f:
        for r in per: f.write(json.dumps(r) + '\n')


if __name__ == '__main__':
    main()
