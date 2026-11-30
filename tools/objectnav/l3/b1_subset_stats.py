"""B1 on the exact P2b / L3b episode subset (langmap_room, six Find categories): does the room constraint matter?
EVALUATOR-ONLY data statistics (task structure, no model, no tuning). Uses the P2b GT (p2b_gt.py) for region labels.

Per task: targets T (regions of the target objects), distractor regions D (other regions with the same LangMap
category). D splits into D_wrong (region type not acceptable for the commanded room: in_room can filter them)
and D_same (an acceptable type, e.g. a second bedroom: in_room cannot). Also: is the object nearest to the start
(euclid, same level, view points) a distractor, and of which kind.

  PYTHONPATH=src .venv/bin/python -I tools/objectnav/l3/b1_subset_stats.py --gt runs/objectnav/l3-p2b-gt
"""
import argparse, collections as C, gzip, json, math, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
import room_type_oracle_v2 as V2  # noqa: E402


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--gt', required=True); ap.add_argument('--langmap', default='~/dl/langmap')
    a = ap.parse_args()
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
    from neusymnav.objectnav.langmap_episodes import load_langmap_set
    root = os.path.expanduser(a.langmap); gts = {}; goals_of = {}
    R = C.defaultdict(C.Counter)
    for ep in load_langmap_set('langmap_room', 'all', DEFAULT_HABITAT_DATA):
        sf = next(n[:-8] for n in os.listdir(a.gt) if n.endswith(ep.scene_short + '.json.gz'))
        gt = gts.setdefault(sf, json.load(gzip.open(os.path.join(a.gt, sf + '.json.gz'))))
        if sf not in goals_of:
            goals_of[sf] = {g['object_id']: g for g in json.load(gzip.open('%s/annotations/%s.json.gz' % (root, sf)))['goals']}
        goals = goals_of[sf]; ro = gt['region_of']; lab = lambda r: gt['regions'][r]['label']
        ok = V2.kb_types(ep.room_name)
        k = R[ep.split]; k['tasks'] += 1
        if not ok: k['oov_room'] += 1; continue
        T = {ro[o] for o in ep.target_object_ids if o in ro}
        objs = [o for o in gt['object_level'].get(ep.langmap_category, []) if o not in ep.target_object_ids]
        Dw, Ds = set(), set()
        for o in objs:
            r = ro.get(o)
            if r is None or r in T: continue
            (Ds if V2.kb_types(lab(r)) & ok else Dw).add(r)
        k['scored'] += 1; k['any_d'] += bool(Dw or Ds); k['d_wrong'] += bool(Dw); k['d_same_only'] += bool(Ds and not Dw)
        s = ep.start_position

        def dist(o):
            g = goals.get(o)
            if g is None: return 1e9
            pts = [v['agent_state']['position'] for v in g.get('view_points', [])] or [g['position']]
            pts = [p for p in pts if abs(p[1] - s[1]) < 1.0] or pts
            return min(math.dist(p, s) for p in pts)
        cand = [(dist(o), 'T') for o in ep.target_object_ids] + \
               [(dist(o), 'Dw' if ro.get(o) in Dw else ('Ds' if ro.get(o) in Ds else 'T')) for o in objs]
        near = min(cand)[1]
        k['nearest_' + near] += 1
        k['by_room_%s' % ep.room_name] += 1; k['by_room_%s_dw' % ep.room_name] += bool(Dw)
    out = ['B1 on the P2b / L3b subset (langmap_room, six Find categories); unit = task']
    for sp in ('dev', 'test'):
        k = R[sp]; n = max(k['scored'], 1)
        out.append('%s: tasks %d (room outside the 8 KB types %d), scored %d' % (sp, k['tasks'], k['oov_room'], k['scored']))
        out.append('  any same-category object outside the targets: %.3f' % (k['any_d'] / n))
        out.append('  distractor in a room of a WRONG type (in_room can filter): %.3f' % (k['d_wrong'] / n))
        out.append('  distractors only in rooms of an acceptable type (in_room cannot): %.3f' % (k['d_same_only'] / n))
        out.append('  nearest same-category object to the start is: target %.3f, wrong-type distractor %.3f, same-type distractor %.3f' % (
            k['nearest_T'] / n, k['nearest_Dw'] / n, k['nearest_Ds'] / n))
        rooms = sorted({x[8:] for x in k if x.startswith('by_room_') and not x.endswith('_dw')})
        out.append('  by commanded room (tasks, with wrong-type distractor): ' + ', '.join(
            '%s %d/%d' % (r, k['by_room_%s_dw' % r], k['by_room_' + r]) for r in rooms))
    print('\n'.join(out))


if __name__ == '__main__':
    main()
