#!/usr/bin/env python3
"""Measurement A of the in_room hold study (EVALUATOR-ONLY, offline, descriptive; journal L3-sequential 03-04/12):
for every candidate whose first in_room check was pending / reject, what did the checks LATER in the same episode say
(more evidence gathered while the robot kept exploring)? Upper reference for "gather more room evidence": if the evidence
of the whole episode never lifts P(room) for the real goal instances, waiting / looking more of the same kind will not.

  python3 -I tools/objectnav/l3/inroom_hold_followup.py --run runs/objectnav/l3-nsadj-dev40 --out runs/objectnav/l3-nsadj-dev40/INROOM_HOLD_A.txt
"""
import argparse, collections as C, json
from pathlib import Path

GOALCLS = {'chair': {'chair'}, 'sofa': {'sofa'}, 'bed': {'bed'}, 'tv_monitor': {'tv', 'tv_monitor', 'television'},
           'toilet': {'toilet'}, 'plant': {'plant'}}


def pval(e):
    p = e.get('P')
    if isinstance(p, dict):
        return max(p.values()) if p else None
    return p


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--run', required=True); ap.add_argument('--out', required=True)
    a = ap.parse_args(); run = Path(a.run)
    cgt = {}
    for l in open(run / 'CAND_GT.jsonl'):
        c = json.loads(l); cgt[(c['uid'], c['cid'])] = c
    rows = []
    for l in open(run / 'trajectories.jsonl'):
        t = json.loads(l); u = t['uid'].split('dev/')[-1]; f = t['diagnostics']['policy'].get('find') or {}
        pr = f.get('predicates', []); first = {}
        for e in pr:
            if 'cid' in e and str(e.get('predicate', '')).startswith('in_room') and e.get('answer') in ('pending', 'reject') \
                    and e['cid'] not in first:
                first[e['cid']] = e
        for cid, e0 in first.items():
            later = [e for e in pr if e.get('cid') == cid and e['step'] > e0['step']]
            checks = [e for e in later if 'answer' in e]
            pmax = max([pval(e) for e in later if pval(e) is not None] or [None], key=lambda x: -1 if x is None else x)
            acc = any(e.get('answer') == 'accept' for e in checks)
            c = cgt.get((u, cid))
            cls = '?' if c is None else ('GOAL' if c['is_goal'] else ('other instance' if c['gt'] in GOALCLS.get(c['target'], set()) else 'wrong class'))
            rows.append(dict(uid=u, cid=cid, cls=cls, step=e0['step'], first=e0['answer'], p0=pval(e0), views=e0.get('ns_views'),
                             evidence=e0.get('evidence'), n_later=len(checks), accept_later=acc, pmax_later=pmax,
                             fired=e0.get('fired')))
    L = ['Measurement A (evaluator-only): %d held candidates (first in_room check pending / reject), run %s' % (len(rows), run.name)]
    for cls in ('GOAL', 'other instance', 'wrong class', '?'):
        R = [r for r in rows if r['cls'] == cls]
        if not R: continue
        L.append('  %-15s n %2d | accepted later %2d | P later >= 0.5 %2d, 0.1-0.5 %2d, < 0.1 or none %2d | P at hold: median %.3f' % (
            cls, len(R), sum(r['accept_later'] for r in R),
            sum((r['pmax_later'] or 0) >= 0.5 for r in R), sum(0.1 <= (r['pmax_later'] or 0) < 0.5 for r in R),
            sum((r['pmax_later'] or 0) < 0.1 for r in R), (sorted(r['p0'] for r in R if r['p0'] is not None) or [float('nan')])[len([r for r in R if r['p0'] is not None]) // 2]))
    L.append('GOAL holds:')
    for r in rows:
        if r['cls'] == 'GOAL':
            L.append('  %-22s cid %2d step %3d %-7s P %s views %s ev %s fired %s | later checks %d, accept %s, max P %s' % (
                r['uid'], r['cid'], r['step'], r['first'], r['p0'], r['views'], r['evidence'], r['fired'], r['n_later'],
                r['accept_later'], r['pmax_later']))
    txt = '\n'.join(L); print(txt); Path(a.out).write_text(txt + '\n')
    with open(a.out.replace('.txt', '.jsonl'), 'w') as f:
        for r in rows: f.write(json.dumps(r) + '\n')


if __name__ == '__main__':
    main()
