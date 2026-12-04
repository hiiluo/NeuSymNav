#!/usr/bin/env python3
"""Build the fixed detector confusion table for label_ns (EVALUATOR-SIDE build of a runtime artifact; journal
L3-sequential 02/12, detector track D). Counts, over candidate tables of DEV-scene runs only (cand_table.py), the
per-frame goal labels of every candidate by its GT class (Laplace +1), and stores log P(label | class) with the class
prompts. Runtime reads only the resulting JSON (no GT at runtime).

  .venv/bin/python -I tools/objectnav/l3/label_confusion_build.py --out configs/objectnav/l3/label-confusion-v1.json T1.pkl ...
"""
import argparse, hashlib, json, pickle, sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from label_posterior_eval import CLASSES, LABELS, PROMPTS, confusion  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('tables', nargs='+')
    a = ap.parse_args()
    rows = []
    for f in a.tables:
        rows += pickle.load(open(f, 'rb'))
    scenes = sorted({r['scene'] for r in rows})
    logL = confusion(rows)
    doc = dict(schema_version=1, name=Path(a.out).stem,
               description='Detector confusion log P(per-frame goal label | GT class) of YOLOE-26m (taxonomy-v1, '
                           'goal-categories-v1) on memory candidates of DEV-scene runs; built 02/12/2026 by '
                           'tools/objectnav/l3/label_confusion_build.py. Used by objectnav/l3/label_ns.py.',
               scenes=scenes, classes=CLASSES, labels=LABELS, prompts=PROMPTS,
               log_likelihood=np.round(logL, 4).tolist(),
               sources=[dict(path=f, sha256=hashlib.sha256(open(f, 'rb').read()).hexdigest()) for f in a.tables],
               n_candidates=len(rows))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(doc, indent=1) + '\n')
    print('scenes %s, %d candidates -> %s' % (scenes, len(rows), a.out))
    for c, row in zip(CLASSES, logL):
        print('  %-10s %s' % (c, ' '.join('%s %.2f' % (l[:5], np.exp(v)) for l, v in zip(LABELS, row))))


if __name__ == '__main__':
    main()
