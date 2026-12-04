#!/usr/bin/env python3
"""L3 fix (the only one allowed) of the L3 layout plan: P_S from through-portal crops (EVALUATOR-ONLY, offline;
journal L3-sequential 03/12 "L3 lần sửa duy nhất"). No replay: reads layout_ps.py rows (decisions, branches, labels,
LR_o, current-room q) and portal_crop_embed.py crops.

  q_b  = mean softmax(100 cos) over the 8 KB room prompts of the branch's portal crops
  psi_b = q_b(S) + (1 - q_b(S)) * 0.5 * sum_{t0 not in S} qn_b(t0) * sum_{t in S} Ahat[t0][t]   (qn = q_b renormalised off S)
          no crop -> the old prior (current-room q through Ahat); here branch -> sum_S q(current room)
  P_S ~ psi_b * LR_o + 1e-3 * A_b / sum A, normalised over every branch of the decision.
Gate (unchanged): pooled AUC >= 0.70 and Brier < Brier(area only); failing stops the layout direction.

  .venv/bin/python -I tools/objectnav/l3/layout_ps_fix.py --rows runs/objectnav/l3-layout/L3_PS.jsonl \
      --crops runs/objectnav/l3-rerender/l3-nsadj-dev40-portals --out runs/objectnav/l3-layout/L3_PS_FIX.txt
"""
import argparse, collections as C, json, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from layout_ps import auc  # noqa: E402

TAU = 100.0
GAMMA = 0.5
TYPES = ['bedroom', 'bathroom', 'kitchen', 'living_room', 'dining_room', 'office', 'hallway', 'utility']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rows', required=True); ap.add_argument('--crops', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--kb', default='configs/objectnav/kb/nssearch-kb-v2.json')
    ap.add_argument('--model-dir', default='local-assets/models/b3/siglip2-base-patch16-224')
    a = ap.parse_args()
    kb = json.loads(Path(a.kb).read_text())
    Ahat = {r: {c: v / sum(row.values()) for c, v in row.items()} for r, row in kb['adjacency'].items() if not r.startswith('_')}
    md = Path(a.model_dir)
    texts = json.loads((md / 'texts.json').read_text()); temb = np.load(md / 'text.npy').astype(np.float32)
    tx = {t: temb[i] for i, t in enumerate(texts)}
    P = np.stack([tx[kb['room_prompts'][t]] for t in TYPES])
    crops = {}
    for f in Path(a.crops).glob('*.npz'):
        z = np.load(f); short = f.stem.split('_dev_')[-1].split('_test_')[-1]
        short = short.replace('_room_', '/room_', 1)
        for s, px, py, e in zip(z['step'], z['px'], z['py'], z['emb']):
            e = e.astype(np.float32); lg = TAU * (P @ (e / np.linalg.norm(e)))
            p = np.exp(lg - lg.max()); crops[(short, int(s), round(float(px), 3), round(float(py), 3))] = p / p.sum()
    rows = [json.loads(l) for l in open(a.rows)]
    dec = C.defaultdict(list)
    for r in rows: dec[r['dec']].append(r)
    n_crop = 0
    for v in dec.values():
        Atot = sum(r['A'] for r in v) + 1e-9
        w = {}
        for r in v:
            S = [TYPES.index(t) for t in r['types']]
            if not r['marked']:
                psi = float(sum(r['q'][i] for i in S)); lo = 1.0
            else:
                qs = [crops.get((r['uid'], int(s), round(r['portal'][0], 3), round(r['portal'][1], 3))) for s in r['views']]
                qs = [q for q in qs if q is not None]
                lo = r['lo']
                if qs:
                    n_crop += 1
                    qb = np.mean(qs, 0); qS = float(qb[S].sum())
                    off = [i for i in range(8) if i not in S]; qn = qb[off] / max(qb[off].sum(), 1e-9)
                    psi = qS + (1 - qS) * GAMMA * sum(qn[k] * sum(Ahat[TYPES[i]][TYPES[j]] for j in S) for k, i in enumerate(off))
                    r['qS_crop'] = qS
                else:
                    psi = r['prior']
            w[id(r)] = psi * lo + 1e-3 * r['A'] / Atot
        tot = sum(w.values())
        for r in v: r['P_fix'] = w[id(r)] / tot
    mk = [r for r in rows if r['marked']]
    A_ = auc([r['P_fix'] for r in mk], [r['pos'] for r in mk])
    B_ = float(np.mean([(r['P_fix'] - r['pos']) ** 2 for r in rows]))
    Ba = float(np.mean([(r['P']['area'] - r['pos']) ** 2 for r in rows]))
    D = C.defaultdict(list)
    for r in mk: D[r['dec']].append(r)
    mixed = [x for x in D.values() if any(r['pos'] for r in x) and not all(r['pos'] for r in x)]
    top = np.mean([max(x, key=lambda r: r['P_fix'])['pos'] for x in mixed]); rnd = np.mean([np.mean([r['pos'] for r in x]) for x in mixed])
    wc = [r for r in mk if 'qS_crop' in r]
    L = ['L3 fix: P_S from through-portal crops (evaluator-only); marked branches %d, with >= 1 crop %d (%.2f)' % (len(mk), n_crop, n_crop / len(mk)),
         '  crop q(S) alone on branches with crops: AUC %.3f (n %d)' % (auc([r['qS_crop'] for r in wc], [r['pos'] for r in wc]), len(wc)),
         '  fix     AUC %.3f  Brier %.4f (area only %.4f)  top-1 on mixed-label decisions %.3f (random %.3f, n %d)' % (A_, B_, Ba, top, rnd, len(mixed)),
         'GATE L3 fix: AUC %.3f (>= 0.70) and Brier %.4f < %.4f -> %s' % (A_, B_, Ba, 'PASS' if A_ >= 0.70 and B_ < Ba else 'FAIL (stop the layout direction)')]
    txt = '\n'.join(L); print(txt); Path(a.out).write_text(txt + '\n')
    with open(str(a.out).replace('.txt', '.jsonl'), 'w') as fh:
        for r in rows: fh.write(json.dumps({k: r[k] for k in ('dec', 'uid', 'b', 'marked', 'pos', 'P_fix') if k in r} | {'P_full': r['P']['full'], 'P_area': r['P']['area'], 'lv': r['lv'], 'lo': r['lo'], 'qS_crop': r.get('qS_crop')}) + '\n')


if __name__ == '__main__':
    main()
