"""Paired comparison A (find without room scope, the find-p2b run) vs B (find + in_room, L3b) on the same LangMap episodes.

Reads <run>/score-0.25m-outcomes.jsonl (LangMap success, 0.25 m) and score-0.1m (paper protocol, reference) of both runs,
pairs by uid, and reports SR / SPL, wins (B succeeds, A fails), losses, net, by commanded room and by Find category,
plus B's in_room trace: room rejects, deferrals by the room, un-rejects, room fallbacks, scope dropped, step deltas.
EVALUATOR-ONLY; the gate of the L3b registration is read from this report.

  PYTHONPATH=src .venv/bin/python -I tools/objectnav/l3/l3b_compare.py --a runs/objectnav/<A> --b runs/objectnav/<B> --split dev
"""
import argparse, collections as C, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))


def outcomes(run: Path, r: str) -> dict:
    p = run / ('score-%sm-outcomes.jsonl' % r)
    return {o['uid']: o for o in map(json.loads, p.read_text().splitlines())} if p.exists() else {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--a', required=True, type=Path); ap.add_argument('--b', required=True, type=Path)
    ap.add_argument('--split', required=True)
    a = ap.parse_args()
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
    from neusymnav.objectnav.langmap_episodes import load_langmap_set
    eps = {e.uid: e for e in load_langmap_set('langmap_room', a.split, DEFAULT_HABITAT_DATA)}
    trace = {}
    for line in (a.b / 'trajectories.jsonl').read_text().splitlines():
        r = json.loads(line)
        f = ((r.get('diagnostics') or {}).get('policy') or {}).get('find') or {}
        preds = [e for e in f.get('predicates', []) if str(e.get('predicate', '')).startswith('in_room')]
        trace[r['uid']] = dict(
            steps=r['steps'], checks=len(preds), answers=C.Counter(e['answer'] for e in preds),
            room_rejects=sum(1 for _, why in f.get('result', {}).get('rejected', []) if why == 'predicate_reject:in_room'),
            unreject=sum(1 for e in f.get('predicates', []) if e.get('kind') == 'unreject'),
            fallback=(f.get('in_room') or {}).get('room_fallback') is not None,
            dropped=(f.get('in_room') or {}).get('scope_dropped'), settled=f.get('settling') is not None)
    steps_a = {json.loads(l)['uid']: json.loads(l)['steps'] for l in (a.a / 'trajectories.jsonl').read_text().splitlines()}
    out = ['L3b paired comparison: A = %s (no room scope), B = %s (in_room), split %s' % (a.a.name, a.b.name, a.split)]
    for r in ('0.25', '0.1'):
        A, B = outcomes(a.a, r), outcomes(a.b, r)
        uids = sorted(set(A) & set(B))
        if not uids:
            out.append('== %s m: no scored pairs (A %d, B %d)' % (r, len(A), len(B))); continue
        n = len(uids)
        sa, sb = sum(A[u]['success'] for u in uids), sum(B[u]['success'] for u in uids)
        pa, pb = sum(A[u]['spl'] for u in uids) / n, sum(B[u]['spl'] for u in uids) / n
        wins = [u for u in uids if B[u]['success'] and not A[u]['success']]
        losses = [u for u in uids if A[u]['success'] and not B[u]['success']]
        out.append('== success radius %s m%s: %d paired episodes' % (r, ' (LangMap, primary)' if r == '0.25' else ' (paper, reference)', n))
        out.append('  SR  A %.3f (%d)  B %.3f (%d)  diff %+.3f   SPL  A %.3f  B %.3f  diff %+.3f' % (sa / n, sa, sb / n, sb, (sb - sa) / n, pa, pb, pb - pa))
        out.append('  wins %d  losses %d  net %+d' % (len(wins), len(losses), len(wins) - len(losses)))
        if r == '0.25':
            by = C.defaultdict(C.Counter)
            for u in uids:
                for key in ('room:' + eps[u].room_name, 'cat:' + eps[u].object_category):
                    k = by[key]; k['n'] += 1; k['a'] += A[u]['success']; k['b'] += B[u]['success']
                    k['w'] += u in wins; k['l'] += u in losses
            for key in sorted(by):
                k = by[key]
                out.append('    %-38s n %3d  SR A %.2f B %.2f  wins %d losses %d' % (key, k['n'], k['a'] / k['n'], k['b'] / k['n'], k['w'], k['l']))
            out.append('  wins:   ' + ', '.join(u.split('/', 2)[2] for u in wins))
            out.append('  losses: ' + ', '.join(u.split('/', 2)[2] for u in losses))
    t = [trace[u] for u in trace]
    if t:
        ans = sum((x['answers'] for x in t), C.Counter())
        out.append('== B in_room trace (%d episodes)' % len(t))
        out.append('  checks %d  answers %s  room rejects %d (episodes %d)  un-rejects %d  room fallbacks %d  settled %d  scope dropped %d' % (
            sum(x['checks'] for x in t), dict(ans), sum(x['room_rejects'] for x in t), sum(x['room_rejects'] > 0 for x in t),
            sum(x['unreject'] for x in t), sum(x['fallback'] for x in t), sum(x['settled'] for x in t), sum(bool(x['dropped']) for x in t)))
        common = [u for u in trace if u in steps_a]
        if common:
            d = sorted(trace[u]['steps'] - steps_a[u] for u in common)
            out.append('  steps B - A: median %+d  mean %+.1f  (B longer in %d / %d)' % (
                d[len(d) // 2], sum(d) / len(d), sum(x > 0 for x in d), len(d)))
    txt = '\n'.join(out); print(txt)
    (a.b / ('L3B_COMPARE_%s.txt' % a.split)).write_text(txt + '\n')


if __name__ == '__main__':
    main()
