#!/usr/bin/env python3
"""Score H2 (peek) and H3 (VLM) P_S against the L3 labels (EVALUATOR-ONLY, offline; journal L3-sequential 03/12 night
pre-registration). Same decisions / branches / labels / LR_o / area-only baseline as layout_ps.py (L3_PS.jsonl).

  psi_b = q_b(S) + (1 - q_b(S)) * 0.5 * sum_{t0 not in S} qn_b(t0) sum_{t in S} Ahat[t0][t]   (as L3 fix)
  P_S ~ psi_b * LR_o * LR_extra + 1e-3 * A_b / sum A, normalised per decision; branch without evidence -> old prior.
  --mode vlm  : q_b = 0.7 on the VLM label, 0.3 spread on the other 7; unknown / unparsed -> uniform
  --mode peek : q_b = mean softmax(100 cos) of the peek view embeddings (crop through the portal, else whole view);
                LR_extra = LR_o_peek from runtime detections in the peek views (score >= 0.25) whose median depth in the
                bbox exceeds the portal depth + 0.3 m (KB object_room, clipped [0.25, 4])
Gate: pooled AUC >= 0.70 and Brier < area only. Also episode-cluster bootstrap intervals and, for vlm, label accuracy vs the
GT type of the branch's first exit (evaluator side, from L3_PS rows + gt).

  .venv/bin/python -I tools/objectnav/l3/layout_ps_alt.py --mode vlm --rows runs/objectnav/l3-layout/L3_PS.jsonl \
      --vlm runs/objectnav/l3-layout/H3_VLM_ANSWERS.jsonl --out runs/objectnav/l3-layout/H3_VLM.txt
  .venv/bin/python -I tools/objectnav/l3/layout_ps_alt.py --mode peek --rows runs/objectnav/l3-layout/L3_PS.jsonl \
      --peek runs/objectnav/l3-layout/peek --out runs/objectnav/l3-layout/H2_PEEK.txt
"""
import argparse, collections as C, json, math, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / 'src'))
from layout_ps import auc  # noqa: E402
from layout_ps_fix import TYPES, TAU, GAMMA  # noqa: E402
from portal_crop_embed import project  # noqa: E402

PEEK_DET_FLOOR = 0.25
BEYOND_M = 0.3


def key_of(r):
    return '%s_d%d_%s' % (r['uid'].replace('/', '_'), r['dec'], r['b'])


def psi_of(qb, S, Ahat):
    qS = float(qb[S].sum()); off = [i for i in range(8) if i not in S]; qn = qb[off] / max(qb[off].sum(), 1e-9)
    return qS + (1 - qS) * GAMMA * sum(qn[k] * sum(Ahat[TYPES[i]][TYPES[j]] for j in S) for k, i in enumerate(off))


def metrics(rows, key):
    mk = [r for r in rows if r['marked']]
    D = C.defaultdict(list)
    for r in mk: D[(r.get('_rep', 0), r['dec'])].append(r)
    mixed = [x for x in D.values() if any(r['pos'] for r in x) and not all(r['pos'] for r in x)]
    return (auc([r[key] for r in mk], [r['pos'] for r in mk]), float(np.mean([(r[key] - r['pos']) ** 2 for r in rows])),
            float(np.mean([max(x, key=lambda r: r[key])['pos'] for x in mixed])) if mixed else float('nan'), len(mixed))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mode', choices=('vlm', 'peek'), required=True); ap.add_argument('--rows', required=True)
    ap.add_argument('--vlm'); ap.add_argument('--peek'); ap.add_argument('--out', required=True)
    ap.add_argument('--kb', default='configs/objectnav/kb/nssearch-kb-v2.json')
    ap.add_argument('--model-dir', default='local-assets/models/b3/siglip2-base-patch16-224')
    ap.add_argument('--boot', type=int, default=2000)
    a = ap.parse_args()
    kb = json.loads(Path(a.kb).read_text())
    Ahat = {r: {c: v / sum(row.values()) for c, v in row.items()} for r, row in kb['adjacency'].items() if not r.startswith('_')}
    objroom = {l: v for l, v in kb['object_room'].items() if not l.startswith('_')}
    rows = [json.loads(l) for l in open(a.rows)]
    ev = {}; extra = {}; cost = {}; L = []
    if a.mode == 'vlm':
        ans = {json.loads(l)['key']: json.loads(l) for l in open(a.vlm)}
        for k, x in ans.items():
            q = np.full(8, 1 / 8)
            if x['label'] in TYPES:
                q = np.full(8, 0.3 / 7); q[TYPES.index(x['label'])] = 0.7
            ev[k] = q
        L.append('H3 VLM: %d answers; label distribution %s' % (len(ans), dict(C.Counter(x['label'] for x in ans.values()))))
    else:
        md = Path(a.model_dir)
        texts = json.loads((md / 'texts.json').read_text()); temb = np.load(md / 'text.npy').astype(np.float32)
        tx = {t: temb[i] for i, t in enumerate(texts)}
        P = np.stack([tx[kb['room_prompts'][t]] for t in TYPES])
        z = np.load(Path(a.peek) / 'peek_emb.npz')
        per = C.defaultdict(list)
        for fid, e in zip(z['fid'], z['emb']):
            e = e.astype(np.float32); lg = TAU * (P @ (e / np.linalg.norm(e))); p = np.exp(lg - lg.max())
            per[str(fid).rsplit('_y', 1)[0]].append(p / p.sum())
        ev = {k: np.mean(v, 0) for k, v in per.items()}
        sys.path.insert(0, str(HERE.parents[2] / 'tools/objectnav/instance'))
        from neusymnav.objectnav.l3.room_type_v3 import RoomTypeV3
        clf = RoomTypeV3.load(a.kb, 'configs/taxonomy-v1.json', 'configs/objectnav/l3/room-alias-v1.json')
        views = {json.loads(l)['frame_id']: json.loads(l) for l in open(Path(a.peek) / 'views' / 'views.jsonl')}
        port = {key_of(r): r['portal'] for r in rows if r['marked'] and r.get('portal')}
        nobj = C.Counter()
        for l in open(Path(a.peek) / 'pred.jsonl'):
            fr = json.loads(l); v = views.get(fr['frame_id'])
            if v is None: continue
            k = v['key']; cost[k] = v['peek_cost_m']
            x = project(v['T_world_camera'], v['K'], *port[k])
            dmap = np.load(Path(a.peek) / 'views' / 'frames' / (fr['frame_id'] + '.npz'))['depth_mm'] / 1000.0
            for d in fr['detections']:
                if d['score'] < PEEK_DET_FLOOR: continue
                lab = clf.label(d['label'])
                if not lab or lab not in objroom or x is None: continue
                x0, y0, x1, y1 = [int(round(c)) for c in d['bbox']]
                patch = dmap[max(0, y0):y1 + 1, max(0, x0):x1 + 1]; patch = patch[patch > 0]
                if not len(patch) or np.median(patch) <= x[1] + BEYOND_M: continue
                row = objroom[lab]
                extra.setdefault(k, []).append(row); nobj[k] += 1
        L.append('H2 peek: %d branches with peek views, %d with >= 1 object beyond the portal (%d objects)' % (
            len(ev), len(extra), sum(nobj.values())))
    dec = C.defaultdict(list)
    for r in rows: dec[r['dec']].append(r)
    n_ev = 0
    for v in dec.values():
        Atot = sum(r['A'] for r in v) + 1e-9; w = {}
        for r in v:
            S = [TYPES.index(t) for t in r['types']]
            if not r['marked']:
                psi, lo = float(sum(r['q'][i] for i in S)), 1.0
            else:
                k = key_of(r); lo = r['lo']
                if k in ev:
                    n_ev += 1; psi = psi_of(ev[k], S, Ahat); r['qS_alt'] = float(ev[k][S].sum())
                else:
                    psi = r['prior']
                lx = 1.0
                for row in extra.get(k, []):
                    lx *= sum(row.get(t, 0.0) for t in r['types']) / len(r['types']) / (np.mean(list(row.values())) + 1e-9)
                lo *= float(np.clip(lx, 0.25, 4.0))
            w[id(r)] = psi * lo + 1e-3 * r['A'] / Atot
        tot = sum(w.values())
        for r in v: r['P_alt'] = w[id(r)] / tot; r['P_area'] = r['P']['area']
    mk = [r for r in rows if r['marked']]
    m_alt, m_area = metrics(rows, 'P_alt'), metrics(rows, 'P_area')
    by = C.defaultdict(list)
    for r in rows: by[r['uid']].append(r)
    eps = sorted(by); rng = np.random.default_rng(0); bs = []
    for _ in range(a.boot):
        samp = []
        for j, u in enumerate(rng.choice(eps, len(eps))):
            samp += [dict(r, _rep=j) for r in by[u]]
        bs.append(metrics(samp, 'P_alt')[:3])
    bs = np.array(bs, float); lo_, hi_ = np.nanpercentile(bs, 2.5, 0), np.nanpercentile(bs, 97.5, 0)
    wq = [r for r in mk if 'qS_alt' in r]
    L.append('branches with evidence %d / %d marked; q(S) alone AUC %.3f (n %d)' % (
        n_ev, len(mk), auc([r['qS_alt'] for r in wq], [r['pos'] for r in wq]), len(wq)))
    L.append('  %-5s AUC %.3f [%.3f, %.3f]  Brier %.4f [%.4f, %.4f] (area only %.4f)  top-1 mixed %.3f [%.3f, %.3f] (n %d)' % (
        a.mode, m_alt[0], lo_[0], hi_[0], m_alt[1], lo_[1], hi_[1], m_area[1], m_alt[2], lo_[2], hi_[2], m_alt[3]))
    if cost:
        c = np.array([cost.get(key_of(r), np.nan) for r in mk], float)
        L.append('  peek cost 2*|robot -> peek point|: median %.2f m, mean %.2f m per branch' % (np.nanmedian(c), np.nanmean(c)))
    ok = m_alt[0] >= 0.70 and m_alt[1] < m_area[1]
    L.append('GATE %s: AUC %.3f (>= 0.70) and Brier %.4f < %.4f -> %s' % (a.mode.upper(), m_alt[0], m_alt[1], m_area[1], 'PASS' if ok else 'FAIL'))
    txt = '\n'.join(L); print(txt); Path(a.out).write_text(txt + '\n')
    with open(a.out.replace('.txt', '.jsonl'), 'w') as fh:
        for r in rows: fh.write(json.dumps({k: r.get(k) for k in ('dec', 'uid', 'b', 'marked', 'pos', 'P_alt', 'qS_alt')}) + '\n')


if __name__ == '__main__':
    main()
