#!/usr/bin/env python3
"""Accuracy, calibration and position bias of a vlm_pair_study.py --logprob run (EVALUATOR-ONLY).

Metrics fixed on 29/11 before the 100-pair logprob run was read:
  p1 = P("1") / (P("1") + P("2")) per order (first answer token); S = (p1(goal, d) + 1 - p1(d, goal)) / 2
  accuracy   VLM picks the goal when S > 0.5 (S == 0.5 counts 1/2); SigLIP on the same pairs
  Brier      mean (1 - S)^2 (label: the goal)
  ECE        5 equal-width bins of confidence max(S, 1 - S), |accuracy - confidence| weighted by count
  bias       mean over pairs and both orders of p1 (0.5 = no position bias; > 0.5 favours image 1)
  same_answer  pairs whose greedy answer is the same digit in both orders
Pass gate (fixed before the run): VLM accuracy >= SigLIP accuracy + 0.10.

    python3 tools/objectnav/instance/vlm_pair_report.py runs/objectnav/l2-vlm-pair-study-lp/pairs.jsonl
"""
import json
import sys

import numpy as np


def report(recs):
    S = np.array([r['score'] for r in recs])
    acc = float(np.mean(np.where(S > 0.5, 1.0, np.where(S < 0.5, 0.0, 0.5))))
    sig = float(np.mean([{'goal': 1, 'tie': .5, 'distractor': 0}[r['siglip']] for r in recs]))
    conf = np.maximum(S, 1 - S)
    hit = np.where(S > 0.5, 1.0, np.where(S < 0.5, 0.0, 0.5))
    ece = 0.0
    bins = []
    for lo in np.arange(0.5, 1.0, 0.1):
        m = (conf >= lo) & ((conf < lo + 0.1) if lo < 0.9 else (conf <= 1.0))
        if m.any():
            ece += m.mean() * abs(hit[m].mean() - conf[m].mean())
            bins.append(dict(conf=[round(lo, 1), round(lo + 0.1, 1)], n=int(m.sum()), acc=round(float(hit[m].mean()), 3),
                             mean_conf=round(float(conf[m].mean()), 3)))
    p1 = np.array([[r['p1_first'], r['p1_second']] for r in recs])
    out = dict(pairs=len(recs), vlm_acc=round(acc, 3), siglip_acc=round(sig, 3), gain=round(acc - sig, 3),
               passes_gate=acc >= sig + 0.10, brier=round(float(np.mean((1 - S) ** 2)), 4), ece=round(float(ece), 4),
               position_bias_p1=round(float(p1.mean()), 3),
               same_answer=sum(r['answers'][0][:1] == r['answers'][1][:1] for r in recs), calibration=bins,
               both_siglip_wrong_vlm_right=sum(r['siglip'] == 'distractor' and r['score'] > 0.5 for r in recs),
               siglip_right_vlm_wrong=sum(r['siglip'] == 'goal' and r['score'] < 0.5 for r in recs))
    return out


if __name__ == '__main__':
    recs = [json.loads(l) for l in open(sys.argv[1])]
    print(json.dumps(report(recs), indent=1))
