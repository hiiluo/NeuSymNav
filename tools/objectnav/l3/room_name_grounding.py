#!/usr/bin/env python3
"""Open room-name grounding vs the current in_room gate (EVALUATOR-ONLY, offline; journal L3-sequential 04/12
pre-registration "Hiểu phòng theo câu lệnh"). No sim; view embeddings re-rendered earlier, text embeddings exported offline.

For every logged in_room check of a run (as inroom_replay.py): label = GT region of the candidate has one of the
instruction's room types. Scores:
  G0     logged gate P (max over the instruction's types)
  S_sig  mean over views and 3 templates of sigmoid(scale * cos + bias) with the INSTRUCTION ROOM NAME (Tie: max over parts)
  S_soft softmax(100 cos) over {8 KB prompts + 'a photo of a <name>.'}, P(name)
  S_comb mean percentile rank of G0 and S_sig
Views = <= 10 latest frames up to the check step looking at the candidate (+-40 deg, <= 4 m).

  PYTHONPATH=src .venv/bin/python -I tools/objectnav/l3/room_name_grounding.py --run runs/objectnav/l3-nsadj-dev40 \
      --emb runs/objectnav/l3-rerender/l3-nsadj-dev40 --gt runs/objectnav/l3-p2b-gt \
      --holds runs/objectnav/l3-nsadj-dev40/INROOM_HOLD_A.jsonl --out runs/objectnav/l3-nsadj-dev40/ROOM_NAME_GROUNDING
"""
import argparse, collections as C, gzip, json, math, os, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from p2b_eval import cells_of, locate  # noqa: E402
from layout_ps import auc  # noqa: E402
from export_room_name_texts import TEMPLATES, names_of  # noqa: E402
import room_type_oracle_v2 as V2  # noqa: E402

VIEW_K, HALF_FOV, MAX_M, TAU = 10, math.radians(40.0), 4.0, 100.0


def prank(x):
    x = np.asarray(x, float); r = np.argsort(np.argsort(x)).astype(float)
    return r / max(len(x) - 1, 1)


def main():
    ap = argparse.ArgumentParser()
    for k in ('run', 'emb', 'gt', 'holds', 'out'):
        ap.add_argument('--' + k, required=True)
    ap.add_argument('--texts', default='configs/objectnav/l3/langmap-room-name-texts-v1.npz')
    a = ap.parse_args()
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
    from neusymnav.objectnav.langmap_episodes import load_langmap_set
    eps = {e.uid: e for e in load_langmap_set('langmap_room', 'dev', Path(DEFAULT_HABITAT_DATA))}
    z = np.load(a.texts); meta = json.loads(str(z['meta']))
    T = {str(t): e.astype(np.float32) for t, e in zip(z['text'], z['emb'])}
    scale, bias = meta['logit_scale'], meta['logit_bias']; KBP = meta['kb_prompts']
    holds = {}
    for r in map(json.loads, open(a.holds)):
        if r['cls'] != '?': holds[(r['uid'], r['cid'], r['step'])] = r['cls'] == 'GOAL'
    run = Path(a.run); gts = {}; rows = []
    for line in open(run / 'trajectories.jsonl'):
        t = json.loads(line); u = t['uid']; ep = eps.get(u); p = t['diagnostics']['policy']; f = p.get('find') or {}
        preds = [e for e in f.get('predicates', []) if str(e.get('predicate', '')).startswith('in_room') and 'answer' in e]
        if not preds or ep is None: continue
        tag = u.replace('/', '_').replace('#', '_')
        ze = np.load(Path(a.emb) / (tag + '.npz')); embs = {int(s): e.astype(np.float32) for s, e in zip(ze['step'], ze['emb'])}
        frT = {json.loads(l)['step']: np.asarray(json.loads(l)['T_world_camera'], float) for l in gzip.open(run / 'evidence' / (tag + '.jsonl.gz'))}
        scene = u.split('/')[2]
        sf = next(n for n in os.listdir(a.gt) if n.endswith(scene + '.json.gz'))
        gt = gts.setdefault(sf, json.load(gzip.open(Path(a.gt) / sf)))
        zf = t['positions'][-1][1]
        owner = {c: rid for rid, r in gt['regions'].items() if r.get('grid') and abs(r['floor_z'] - zf) < 1.0 for c in cells_of(r['grid'])[1]}
        cands = {c['cid']: c for c in p.get('candidates', [])}
        nm = [n.lower() for n in names_of(ep.room_name)]
        for e in preds:
            c = cands.get(e['cid'])
            if c is None: continue
            cxy = tuple(c['centroid_xy']); types = set(e['predicate'].split(':', 1)[1].split('|'))
            g = locate(cxy, owner, 0.5)
            if g is None: continue
            pos = bool(V2.kb_types(gt['regions'][g]['label']) & types)
            V = []
            for s_ in range(e['step'], -1, -1):
                Tm = frT.get(s_); em = embs.get(s_)
                if Tm is None or em is None: continue
                dx, dy = cxy[0] - Tm[0, 3], cxy[1] - Tm[1, 3]
                off = (math.atan2(dy, dx) - math.atan2(Tm[1, 2], Tm[0, 2]) + math.pi) % (2 * math.pi) - math.pi
                if abs(off) <= HALF_FOV and math.hypot(dx, dy) <= MAX_M:
                    V.append(em / np.linalg.norm(em))
                    if len(V) >= VIEW_K: break
            if not V: continue
            V = np.stack(V)
            sig = max(float(np.mean([1 / (1 + np.exp(-(scale * (V @ T[tp.format(n)]) + bias))) for tp in TEMPLATES])) for n in nm)
            soft = []
            for n in nm:
                M = np.stack([T[k] for k in KBP] + [T[TEMPLATES[0].format(n)]])
                lg = TAU * (V @ M.T); q = np.exp(lg - lg.max(1, keepdims=True)); q /= q.sum(1, keepdims=True)
                soft.append(float(q[:, -1].mean()))
            P = e.get('P'); g0 = max(P.values()) if isinstance(P, dict) and P else (P if isinstance(P, (int, float)) else None)
            if g0 is None: continue
            rows.append(dict(uid=u.split('dev/')[-1], room=ep.room_name, cid=e['cid'], step=e['step'], answer=e['answer'], pos=pos,
                             G0=float(g0), S_sig=sig, S_soft=max(soft), hold=holds.get((u.split('dev/')[-1], e['cid'], e['step']))))
    G0, SS = prank([r['G0'] for r in rows]), prank([r['S_sig'] for r in rows])
    for r, x, y in zip(rows, G0, SS): r['S_comb'] = (x + y) / 2
    y = [r['pos'] for r in rows]; H = [r for r in rows if r['hold'] is not None]
    L = ['Room-name grounding (evaluator-only), run %s: %d in_room checks (%d right room, %d wrong room); %d of the 34 holds matched '
         '(%d goal / %d not)' % (run.name, len(rows), sum(y), len(y) - sum(y), len(H), sum(r['hold'] for r in H), sum(not r['hold'] for r in H))]
    res = {}
    for k in ('G0', 'S_sig', 'S_soft', 'S_comb'):
        A_all = auc([r[k] for r in rows], y); A_h = auc([r[k] for r in H], [r['hold'] for r in H]) if H else float('nan')
        res[k] = (A_all, A_h)
        L.append('  %-6s AUC all checks %.3f | AUC holds (goal vs not) %.3f' % (k, A_all, A_h))
    by = C.defaultdict(list)
    for r in rows: by[r['room']].append(r)
    L.append('  AUC by instruction room (n right / wrong): ' + '; '.join('%s %d/%d G0 %.2f S_sig %.2f S_comb %.2f' % (
        rm, sum(r['pos'] for r in R), sum(not r['pos'] for r in R), auc([r['G0'] for r in R], [r['pos'] for r in R]),
        auc([r['S_sig'] for r in R], [r['pos'] for r in R]), auc([r['S_comb'] for r in R], [r['pos'] for r in R])) for rm, R in sorted(by.items())))
    neg_acc = sum(1 for r in rows if not r['pos'] and r['answer'] == 'accept'); pos_acc = sum(1 for r in rows if r['pos'] and r['answer'] == 'accept')
    for k in ('S_sig', 'S_comb'):
        negs = sorted((r[k] for r in rows if not r['pos']), reverse=True)
        thr = negs[neg_acc - 1] if neg_acc > 0 else max(negs) + 1e-9
        got = sum(1 for r in rows if r['pos'] and (r[k] >= thr if neg_acc > 0 else r[k] > thr))
        L.append('  at G0\'s wrong-room accepts (%d): G0 accepts %d right-room checks, %s accepts %d' % (neg_acc, pos_acc, k, got))
    best = max(('S_sig', 'S_comb'), key=lambda k: res[k][0])
    ok = res[best][0] >= res['G0'][0] + 0.05 and res[best][1] >= 0.70
    L.append('GATE: best of {S_sig, S_comb} = %s, AUC all %.3f (G0 %.3f, needs +0.05) and holds %.3f (>= 0.70) -> %s' % (
        best, res[best][0], res['G0'][0], res[best][1], 'PASS' if ok else 'FAIL'))
    txt = '\n'.join(L); print(txt); Path(a.out + '.txt').write_text(txt + '\n')
    with open(a.out + '.jsonl', 'w') as fh:
        for r in rows: fh.write(json.dumps(r) + '\n')


if __name__ == '__main__':
    main()
