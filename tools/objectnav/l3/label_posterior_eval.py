#!/usr/bin/env python3
"""Offline evaluation of a candidate label posterior (EVALUATOR-ONLY; journal L3-sequential 02/12, detector track D).

Per memory candidate, a posterior over the goal classes + 'other' from
  (a) detector evidence: sum over its detections of log P(label | class), the confusion likelihood estimated on the
      TRAINING scenes (leave-one-scene-out), tempered by n^-0.5 (detections of one object are not independent);
  (b) SigLIP2 crops: mean image embedding of up to 8 crops, cosine to class prompts (max over a class's prompts),
      softmax with temperature tau;
  posterior = softmax(w_det * (a) + log softmax(b)).
Decision for target T: accept when P(T) >= theta. Baseline: the policy's own confirmed flag (detector rule + vote).
Reports, per target class, precision / recall of accepted candidates against the GT class (cand_table.py), both for
candidates that carry >= 1 detection of T (the policy's pool) and for all candidates (recall gained from relabelling,
e.g. armchairs the detector calls sofa).

  .venv/bin/python -I tools/objectnav/l3/label_posterior_eval.py <CAND_TABLE.pkl> [...]
"""
import argparse, collections as C, json, pickle
from pathlib import Path

import numpy as np

CLASSES = ['bed', 'chair', 'sofa', 'tv_monitor', 'toilet', 'plant', 'other']
PROMPTS = {
    'bed': ['a bed'], 'chair': ['a chair', 'an armchair'], 'sofa': ['a sofa'],
    'tv_monitor': ['a television', 'a computer monitor'], 'toilet': ['a toilet'],
    'plant': ['a potted plant', 'a houseplant', 'flowers in a vase'],
    'other': ['a bench', 'a stool', 'a table', 'a pillow', 'a picture frame', 'a painting', 'a mirror', 'a window',
              'a cabinet', 'a lamp', 'a fireplace', 'a vase without plants', 'a sink', 'a bathtub', 'a curtain',
              'a towel', 'a basket'],
}
LABELS = ['bed', 'chair', 'sofa', 'tv_monitor', 'toilet', 'plant']
MD = Path('local-assets/models/b3/siglip2-base-patch16-224')


def text_bank():
    texts = json.loads((MD / 'texts.json').read_text())
    temb = np.load(MD / 'text.npy').astype(np.float32)
    temb /= np.linalg.norm(temb, axis=1, keepdims=True)
    ti = {t: i for i, t in enumerate(texts)}
    return [[ti[p] for p in PROMPTS[c]] for c in CLASSES], temb


def clip_scores(rows, idx, temb):
    for r in rows:
        if r['crops'] is None:
            r['cs'] = None; continue
        e = r['crops'].mean(0); e = e / np.linalg.norm(e)
        s = temb @ e
        r['cs'] = np.array([s[ix].max() for ix in idx])


def confusion(rows):
    """log P(label | class) from detections of training candidates (class = GT class)."""
    M = np.ones((len(CLASSES), len(LABELS)))              # Laplace
    for r in rows:
        if r['gt'] == 'none': continue
        k = CLASSES.index(r['gt'] if r['gt'] in CLASSES else 'other')
        for lab, n in r['labs'].items():
            if lab in LABELS: M[k, LABELS.index(lab)] += n
    return np.log(M / M.sum(1, keepdims=True))


def posterior(r, logL, w_det, tau):
    n = sum(v for l, v in r['labs'].items() if l in LABELS)
    det = np.zeros(len(CLASSES))
    for lab, v in r['labs'].items():
        if lab in LABELS: det += v * logL[:, LABELS.index(lab)]
    det = det / max(1.0, np.sqrt(n))
    z = w_det * det
    if r['cs'] is not None:
        c = r['cs'] / tau; c = c - c.max(); z = z + c - np.log(np.exp(c).sum())
    z = z - z.max(); p = np.exp(z); return p / p.sum()


MIN_CROPS = 2


def ns_accept(r, theta, ns_classes):
    """Runtime rule (label_ns.decide): no crop -> detector rule; < MIN_CROPS crops -> not yet; else P(T) >= theta."""
    T = r['target']
    if T not in ns_classes or r['crops'] is None:
        return r['confirmed']
    if len(r['crops']) < MIN_CROPS:
        return False
    return r['post'][CLASSES.index(T)] >= theta


def evaluate(rows, w_det, tau, theta, by_scene=True, ns_classes=tuple(LABELS)):
    scenes = sorted({r['scene'] for r in rows})
    for s in scenes:
        train = [r for r in rows if r['scene'] != s] if by_scene else rows
        logL = confusion(train)
        for r in rows:
            if r['scene'] == s:
                r['post'] = posterior(r, logL, w_det, tau)
    out = {}
    for T in LABELS:
        k = CLASSES.index(T)
        pool = [r for r in rows if r['target'] == T and r['gt'] != 'none']
        withT = [r for r in pool if r['labs'].get(T, 0) > 0]
        base = [r for r in withT if r['confirmed']]
        acc = [r for r in pool if r['post'][k] >= theta]
        acc_w = [r for r in withT if r['post'][k] >= theta]
        pos_all = sum(r['gt'] == T for r in pool)
        out[T] = dict(n=len(pool), pos=pos_all,
                      base=(len(base), sum(r['gt'] == T for r in base)),
                      ns_pool=(len(acc_w), sum(r['gt'] == T for r in acc_w)),
                      ns_all=(len(acc), sum(r['gt'] == T for r in acc)),
                      goal_base=sum(r['is_goal'] for r in base), goal_ns=sum(r['is_goal'] for r in acc),
                      goals=sum(r['is_goal'] for r in pool))
    # episode proxy: the earliest-seen accepted candidate (first_frame) decides the episode
    ep = C.defaultdict(list)
    for r in rows:
        ep[r.get('ep', r['uid'])].append(r)
    for name, acc_fn in (('base', lambda r: r['confirmed']),
                         ('NS', lambda r: ns_accept(r, theta, ns_classes))):
        res = C.Counter()
        for uid, rs in ep.items():
            T = rs[0]['target']
            if T not in LABELS: continue
            acc = sorted([r for r in rs if acc_fn(r)], key=lambda r: r.get('first_frame', 0))
            res['ok' if acc and acc[0]['gt'] == T else ('wrong' if acc else 'none')] += 1
        out['_ep_' + name] = dict(res)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('tables', nargs='+')
    ap.add_argument('--w-det', type=float, nargs='+', default=[0.0, 0.5, 1.0, 2.0])
    ap.add_argument('--tau', type=float, nargs='+', default=[0.01, 0.02])
    ap.add_argument('--theta', type=float, nargs='+', default=[0.5])
    ap.add_argument('--ns-classes', default=','.join(LABELS))
    ap.add_argument('--brief', action='store_true')
    a = ap.parse_args()
    rows = []
    for f in a.tables:
        rs = pickle.load(open(f, 'rb'))
        for r in rs:
            r['ep'] = (f, r['uid'])                       # the same episode in two runs is two episodes
        rows += rs
    idx, temb = text_bank()
    clip_scores(rows, idx, temb)
    print('candidates %d from %s' % (len(rows), ', '.join(Path(f).parent.name for f in a.tables)))
    a.theta = a.theta[0] if False else a.theta
    print('per target T: candidates of T episodes; base = policy confirmed (pool: has a T detection); '
          'NS = P(T) >= theta (pool | all candidates); entries = accepted / of which GT is T; goal = accepted goal instances')
    nsc = tuple(a.ns_classes.split(','))
    for w in a.w_det:
      for tau in a.tau:
        for theta in a.theta:
            res = evaluate(rows, w, tau, theta, ns_classes=nsc)
            print('-- w_det %.2f tau %.3f theta %.2f (NS classes %s)' % (w, tau, theta, a.ns_classes))
            if a.brief:
                print('   episode proxy: base %s | NS %s' % (res['_ep_base'], res['_ep_NS'])); continue
            print('   episode proxy (earliest accepted candidate): base %s | NS %s' % (res['_ep_base'], res['_ep_NS']))
            for T, v in res.items():
                if T.startswith('_'): continue
                print('   %-10s n %4d posT %3d goals %3d | base %3d/%3d (goal %2d) | NS pool %3d/%3d | NS all %3d/%3d (goal %2d)'
                      % (T, v['n'], v['pos'], v['goals'], v['base'][0], v['base'][1], v['goal_base'],
                         v['ns_pool'][0], v['ns_pool'][1], v['ns_all'][0], v['ns_all'][1], v['goal_ns']))


if __name__ == '__main__':
    main()


def episode_diff(table, w_det=0.0, tau=0.01, theta=0.5, ns_classes=('bed', 'chair', 'sofa', 'tv_monitor')):
    """Per episode of one run: earliest accepted candidate under the policy rule vs NS (for the journal)."""
    rows = pickle.load(open(table, 'rb'))
    idx, temb = text_bank(); clip_scores(rows, idx, temb)
    evaluate(rows, w_det, tau, theta, ns_classes=ns_classes)
    ep = C.defaultdict(list)
    for r in rows:
        ep[r['uid']].append(r)
    out = []
    for uid, rs in ep.items():
        T = rs[0]['target']
        def first(fn):
            acc = sorted([r for r in rs if fn(r)], key=lambda r: r['first_frame'])
            return acc[0] if acc else None
        b = first(lambda r: r['confirmed'])
        n = first(lambda r: ns_accept(r, theta, ns_classes))
        f = lambda r: '-' if r is None else 'g%d:%s%s' % (r['cid'], r['gt_name'][:10], '*' if r['is_goal'] else '')
        if (b and b['cid']) != (n and n['cid']):
            out.append('%-36s %-10s success %d | base %-22s NS %s' % (uid.split('/', 2)[-1], T, rs[0]['success'], f(b), f(n)))
    return out
