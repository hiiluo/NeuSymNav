#!/usr/bin/env python3
"""Why did the agent pass the goal and not stop? (EVALUATOR-ONLY, offline; journal L3-sequential 03/12).

For every failed episode whose trajectory came within --near-m of the goal view points (dtg_min_m from the 0.25 m
outcomes), print a step-level digest:
  - closest approach step, Euclidean distance robot -> nearest goal object at that step;
  - goal candidates = memory candidates whose centroid lies within R_M of a goal object (cand_gt logic): views per label,
    best score, confirmed / rejected, first step a detection with that cid was seen (evidence), labels seen;
  - every policy event touching a goal candidate, and all events in a +-W step window around the closest approach;
  - the final stop (candidate, its GT class from CAND_GT.jsonl).

  PYTHONPATH=src .venv/bin/python -I tools/objectnav/l3/near_goal_diag.py --run runs/objectnav/l3-nsadj-dev40 \
      --split dev > runs/objectnav/l3-nsadj-dev40/NEAR_GOAL_DIAG.txt
"""
import argparse, collections, gzip, json, math, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))
R_M = 1.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True)
    ap.add_argument('--split', default='dev')
    ap.add_argument('--near-m', type=float, default=0.25)
    ap.add_argument('--window', type=int, default=25)
    ap.add_argument('--skip-scene', default='k1cupFYWXJ6')
    a = ap.parse_args()
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
    from neusymnav.objectnav.langmap_episodes import load_langmap_set
    eps = {e.uid: e for e in load_langmap_set('langmap_room', a.split, Path(DEFAULT_HABITAT_DATA))}
    run = Path(a.run)
    outc = {json.loads(l)['uid']: json.loads(l) for l in open(run / 'score-0.25m-outcomes.jsonl')}
    cgt = {}
    for l in open(run / 'CAND_GT.jsonl'):
        c = json.loads(l); cgt[(c['uid'], c['cid'])] = c
    for line in open(run / 'trajectories.jsonl'):
        t = json.loads(line); o = outc[t['uid']]
        if o['success'] or o['dtg_min_m'] >= a.near_m or a.skip_scene in t['uid']:
            continue
        ep = eps[t['uid']]; short = t['uid'].split('dev/')[-1]
        goals = [(g.position[0], -g.position[2]) for g in ep.goals]
        pos = [(p[0], -p[2]) for p in t['positions']]
        k = o['dtg_min_step']
        pol = t['diagnostics']['policy']
        cands = {c['cid']: c for c in pol.get('candidates', [])}
        goal_cids = [cid for cid, c in cands.items() if min(math.dist(tuple(c['centroid_xy']), g) for g in goals) <= R_M]
        # evidence: first/last step each goal cid was detected, labels
        seen = collections.defaultdict(lambda: dict(first=None, last=None, labels=collections.Counter(), n=0))
        ev_file = run / 'evidence' / (t['uid'].replace('/', '_') + '.jsonl.gz')
        near_steps_det = []
        if ev_file.exists():
            for l in gzip.open(ev_file, 'rt'):
                f = json.loads(l)
                for d in f.get('detections', []):
                    cid = d.get('cid')
                    if cid in goal_cids:
                        s = seen[cid]; s['n'] += 1; s['labels'][d['label']] += 1
                        s['first'] = f['step'] if s['first'] is None else s['first']; s['last'] = f['step']
                if abs(f['step'] - k) <= a.window:
                    near_steps_det.append((f['step'], [(d['label'], round(d['score'], 2), d.get('cid')) for d in f.get('detections', [])]))
        print('=' * 100)
        print('%s  target=%s  instr=%r  end=%s  steps=%d' % (short, pol['target'], getattr(ep, 'instruction', None) or '',
                                                           t['diagnostics']['end_reason'], o['steps']))
        print('  closest approach: step %d, dtg %.2f m (geodesic to view point); robot->nearest goal object %.2f m'
              % (k, o['dtg_min_m'], min(math.dist(pos[k], g) for g in goals)))
        print('  goal candidates (centroid <= %.1f m of a goal object): %s' % (R_M, goal_cids or 'NONE'))
        for cid in goal_cids:
            c = cands[cid]; s = seen[cid]
            print('    cid %-3s views %s best %s confirmed=%s rejected=%s | detected %d frames, steps %s..%s, labels %s'
                  % (cid, c['views'], {kk: round(v, 2) for kk, v in c['best'].items()}, c['confirmed'], c['rejected'],
                     s['n'], s['first'], s['last'], dict(s['labels'])))
            for extra in ('label_ns', 'ns', 'posterior', 'in_room', 'room'):
                if extra in c:
                    print('       %s: %s' % (extra, json.dumps(c[extra])[:300]))
        print('  events touching goal candidates:')
        for e in pol['events']:
            if e.get('target') in goal_cids:
                print('    step %4d %-9s %s (cid %s)' % (e['step'], e['state'], e['note'], e['target']))
        print('  events within +-%d steps of closest approach:' % a.window)
        for e in pol['events']:
            if abs(e['step'] - k) <= a.window:
                print('    step %4d %-9s %s (cid %s)' % (e['step'], e['state'], e['note'], e['target']))
        hits = [(s, d) for s, d in near_steps_det if any(x[2] in goal_cids for x in d)]
        print('  frames near closest approach with a goal-candidate detection: %d / %d' % (len(hits), len(near_steps_det)))
        dets = collections.Counter(x[0] for _, d in near_steps_det for x in d)
        print('  labels detected near closest approach: %s' % dict(dets.most_common(8)))
        st = pol.get('stop') or {}
        sc = cgt.get((short, st.get('cid')))
        print('  final: %s cid %s -> GT %s (d_goal %s)' % (st.get('note'), st.get('cid'), sc and sc['gt'], sc and sc['d_goal']))


if __name__ == '__main__':
    main()
