"""What happened to the RIGHT candidate in failed find episodes (EVALUATOR-ONLY, descriptive; journal L3-sequential 01/12).
Right candidate = memory candidate with views of the goal class whose centre lies in a GT region of a target object
(<= 0.5 m, p2b_gt). For each failed episode with one: was it approached (event 'confirmed' with it as target), its in_room
answers, the deferral / rejection notes after facing it, the candidate's views / best score / confirmed flag, and what the
episode did instead (stop candidate, end reason).
  .venv/bin/python -I tools/objectnav/l3/right_cand_diag.py runs/objectnav/<run> [gt dir]
"""
import collections as C, gzip, json, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from p2b_eval import cells_of, locate  # noqa: E402
from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA  # noqa: E402
from neusymnav.objectnav.langmap_episodes import load_langmap_set  # noqa: E402

run = Path(sys.argv[1]); gtd = Path(sys.argv[2] if len(sys.argv) > 2 else 'runs/objectnav/l3-p2b-gt')
eps = {e.uid: e for e in load_langmap_set('langmap_room', 'dev', DEFAULT_HABITAT_DATA)}
out = {json.loads(l)['uid']: json.loads(l) for l in open(run / 'score-0.25m-outcomes.jsonl')}
gts = {}; rows = []
for line in open(run / 'trajectories.jsonl'):
    t = json.loads(line); u = t['uid']; o = out[u]
    if o['success']: continue
    e = eps[u]; sf = next(n for n in os.listdir(gtd) if n.endswith(e.scene_short + '.json.gz'))
    g = gts.setdefault(sf, json.load(gzip.open(gtd / sf)))
    T = {g['region_of'][x] for x in e.target_object_ids if x in g['region_of']}
    own = {c: r for r in T if g['regions'][r].get('grid') for c in cells_of(g['regions'][r]['grid'])[1]}
    p = t['diagnostics']['policy']; cat = p['target']; f = p.get('find') or {}
    good = [c for c in p.get('candidates', []) if c['views'].get(cat) and locate(tuple(c['centroid_xy']), own, 0.5) is not None]
    if not good: continue
    gid = {c['cid'] for c in good}
    ev = p['events']; approached, after_face = set(), C.Counter(); last_faced = None
    for x in ev:                                  # rejection notes go to the last candidate targeted (confirmed / settle / faced)
        if x['note'] in ('confirmed', 'settle') and x.get('target') in gid: approached.add(x['target'])
        if x['note'] in ('confirmed', 'settle', 'faced', 'arrived_early', 'arrived_far', 'arrived'):
            last_faced = x.get('target')
        elif x['note'].startswith('reject') and last_faced in gid: after_face[x['note']] += 1; last_faced = None
    inr = C.Counter(x['answer'] for x in f.get('predicates', []) if str(x.get('predicate', '')).startswith('in_room') and x.get('cid') in gid)
    rej = [w for c, w in (f.get('result') or {}).get('rejected', []) if c in {'g%d' % i for i in gid}]
    st = p.get('stop') or {}
    first = min(c['first_frame'] for c in good)
    rows.append(dict(uid=u.split('dev/')[-1], room=e.room_name, cat=cat, fail=o['failure_mode'], steps=t['steps'],
                     end=p['events'][-1]['note'] if p['events'] else None, stop_cid=st.get('cid'),
                     stop_good=st.get('cid') in gid, right=[dict(cid=c['cid'], views=c['views'].get(cat),
                     best=round(c['best'].get(cat, 0), 2), confirmed=c['confirmed'], first=c['first_frame'],
                     other={k: v for k, v in c['views'].items() if k != cat}) for c in good],
                     first_seen=first, approached=sorted(approached), in_room=dict(inr), after_face=dict(after_face),
                     result_rejected=rej))
for r in rows: print(json.dumps(r, ensure_ascii=False))
