#!/usr/bin/env python3
"""Measurement A2 of the in_room hold study (EVALUATOR-ONLY, offline, descriptive; journal L3-sequential 04/12):
for each held candidate (first in_room check pending / reject), rebuild the check's evidence objects as inroom_replay.py
does (memory candidates + context objects seen by that step within 2.5 m, reduced to the logged name table) and ask
where the CONTRADICTING anchors lie: an anchor is contradicting when its KB label points to a room type outside the
instruction's types (KB object_room: P(label | t_out) / mean_t P >= 3 for some t_out, and < 1.5 for every instruction type).
Each anchor's GT region vs the candidate's GT region: same room / other room / unlabelled.

  python3 -I tools/objectnav/l3/inroom_contamination.py --run runs/objectnav/l3-nsadj-dev40 --gt runs/objectnav/l3-p2b-gt \
      --holds runs/objectnav/l3-nsadj-dev40/INROOM_HOLD_A.jsonl --out runs/objectnav/l3-nsadj-dev40/INROOM_HOLD_A2.txt
"""
import argparse, collections as C, gzip, json, math, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from p2b_eval import cells_of, locate  # noqa: E402
from neusymnav.objectnav.l3.room_type_v3 import RoomTypeV3  # noqa: E402

RADIUS = 2.5
LABEL_OF = dict(tv_monitor='television')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True); ap.add_argument('--gt', required=True); ap.add_argument('--holds', required=True)
    ap.add_argument('--out', required=True); ap.add_argument('--kb', default='configs/objectnav/kb/nssearch-kb-v2.json')
    a = ap.parse_args()
    kb = json.loads(Path(a.kb).read_text())
    objroom = {l: v for l, v in kb['object_room'].items() if not l.startswith('_')}
    clf = RoomTypeV3.load(a.kb, 'configs/taxonomy-v1.json', 'configs/objectnav/l3/room-alias-v1.json')
    holds = {(r['uid'], r['cid'], r['step']): r for r in map(json.loads, open(a.holds))}
    run = Path(a.run); gts = {}
    agg = C.defaultdict(C.Counter); per = []
    for line in open(run / 'trajectories.jsonl'):
        t = json.loads(line); u = t['uid'].split('dev/')[-1]; p = t['diagnostics']['policy']; f = p.get('find') or {}
        preds = [e for e in f.get('predicates', []) if str(e.get('predicate', '')).startswith('in_room') and 'names' in e]
        scene = t['uid'].split('/')[2]
        sf = next(n for n in os.listdir(a.gt) if n.endswith(scene + '.json.gz'))
        gt = gts.setdefault(sf, json.load(gzip.open(Path(a.gt) / sf)))
        z = t['positions'][-1][1]
        owner = {c: rid for rid, r in gt['regions'].items() if r.get('grid') and abs(r['floor_z'] - z) < 1.0
                 for c in cells_of(r['grid'])[1]}
        cands = {c['cid']: c for c in p.get('candidates', [])}
        objs = []
        for c in cands.values():
            for cat, v in c['views'].items():
                if v: objs.append(dict(oid='g%d' % c['cid'], name=LABEL_OF.get(cat, cat), center=tuple(c['centroid_xy']), first=c['first_frame']))
        for o in f.get('context_objects', []):
            b = o['box']; objs.append(dict(oid=o['id'], name=o['label'], center=((b[0] + b[3]) / 2, (b[1] + b[4]) / 2), first=o['first_frame']))
        for e in preds:
            h = holds.get((u, e['cid'], e['step']))
            if h is None or e['cid'] not in cands:
                continue
            types = set(e['predicate'].split(':', 1)[1].split('|'))
            cxy = tuple(cands[e['cid']]['centroid_xy']); g_c = locate(cxy, owner, 0.5)
            pool = sorted(((math.dist(o['center'], cxy), o) for o in objs if o['first'] <= e['step'] and math.dist(o['center'], cxy) <= RADIUS),
                          key=lambda x: x[0])
            left = dict(e['names']); rec = C.Counter(); names = []
            for d, o in pool:
                if o['oid'] == 'g%d' % e['cid'] or left.get(o['name'], 0) <= 0:
                    continue
                left[o['name']] -= 1
                lab = clf.label(o['name'])
                if not lab or lab not in objroom:
                    continue
                row = objroom[lab]; m = sum(row.values()) / len(row)
                out_t = [t_ for t_, v in row.items() if t_ not in types and v / m >= 3.0]
                if not out_t or any(row.get(t_, 0) / m >= 1.5 for t_ in types):
                    continue
                g_o = locate(o['center'], owner, 0.5)
                where = 'unlabelled' if g_o is None or g_c is None else ('same room' if g_o == g_c else 'other room')
                rec[where] += 1; names.append('%s@%s(%.1fm)' % (o['name'], where.split()[0], d))
            agg[h['cls']].update(rec)
            per.append((h['cls'], u, e['cid'], e['step'], h['first'], dict(rec), names))
    L = ['Measurement A2 (evaluator-only): where do the contradicting anchors of held candidates lie? run %s' % run.name]
    for cls in ('GOAL', 'other instance', 'wrong class', '?'):
        c = agg[cls]; n = sum(c.values())
        if n:
            L.append('  %-15s anchors %3d: same room %3d (%.0f %%), other room %3d (%.0f %%), unlabelled %3d' % (
                cls, n, c['same room'], 100 * c['same room'] / n, c['other room'], 100 * c['other room'] / n, c['unlabelled']))
    holds_with = C.Counter((x[0], bool(x[5].get('other room')) and not x[5].get('same room')) for x in per)
    L.append('holds whose contradicting anchors are ALL in another room (and >= 1): ' + ', '.join(
        '%s %d/%d' % (cls, holds_with[(cls, True)], holds_with[(cls, True)] + holds_with[(cls, False)]) for cls in ('GOAL', 'other instance', 'wrong class', '?')
        if holds_with[(cls, True)] + holds_with[(cls, False)]))
    L.append('per hold (class, episode, cid, step, first answer, anchors):')
    for x in per:
        L.append('  %-14s %-22s cid %2d step %3d %-7s %s %s' % (x[0], x[1], x[2], x[3], x[4], x[5], ' '.join(x[6])[:160]))
    txt = '\n'.join(L); print(txt); Path(a.out).write_text(txt + '\n')


if __name__ == '__main__':
    main()
