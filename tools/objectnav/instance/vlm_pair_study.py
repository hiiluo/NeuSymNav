#!/usr/bin/env python3
"""Oracle pair study: can the local VLM tell the described instance from a same-category one? (EVALUATOR-ONLY)

Decides whether a VLM check is worth a simulator run, before writing it into ``find``. Inputs as in
attribute_study.py: perfect-detection crops of every pool instance (attribute_crops.py) and the anchor
study rows (pools). Per goal with at least one distractor, one distractor is drawn (seeded), and the
largest crop of each instance is shown to Qwen3-VL-2B (llama.cpp, CPU, local files) as two images with
the instance text; answer "1" or "2". The 2B model follows the answer order (B1 journal 20/11), so each
pair is asked in both orders and only a consistent answer counts: pick goal / pick distractor / tie
(inconsistent or unparsable). Compared on the same pairs with SigLIP (attribute_study.py rows: the
goal's mean-crop similarity above the distractor's). P(goal) counts a tie as 1/2. DEV goals only by
default (the TEST goals stay unseen).

``--logprob`` (29/11): instead of the answers, read P("1") and P("2") of the first answer token (renormalised
over the two) in both orders; s = (P(goal first) + P(goal second)) / 2 cancels a constant position bias and
the VLM picks the goal when s > 0.5 (a tie only at s == 0.5). ``--exclude`` takes earlier pairs.jsonl files:
their (goal, distractor) pairs are not drawn again (a fresh distractor, or the goal is skipped).

    .venv/bin/python tools/objectnav/instance/vlm_pair_study.py --crops runs/objectnav/l2-attr-crops \
        --anchors runs/objectnav/l2-anchor-study/rows.jsonl --attr runs/objectnav/l2-attr-study/rows.jsonl \
        --out runs/objectnav/l2-vlm-pair-study --limit 100
"""
import argparse
import base64
import io
import math
import json
import random
import re
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))

PROMPT = ('Both images show a {cat}. Description: "{text}" Which image shows the {cat} that matches the '
          'description? Answer with only the number 1 or 2.')


def best_crop(npz: Path):
    z = np.load(npz, allow_pickle=True)
    crops = list(z['crops'])
    if not crops:
        return None
    return max(crops, key=lambda c: c.shape[0] * c.shape[1])


def _png(im) -> str:
    from PIL import Image
    buf = io.BytesIO()
    Image.fromarray(np.asarray(im, np.uint8)).save(buf, format='PNG')
    return 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode()


def ask(port, ims, text) -> str:
    content = [dict(type='image_url', image_url=dict(url=_png(i))) for i in ims] + [dict(type='text', text=text)]
    body = dict(messages=[dict(role='user', content=content)], temperature=0, max_tokens=4, logprobs=True,
                top_logprobs=10)
    req = urllib.request.Request('http://127.0.0.1:%d/v1/chat/completions' % port, json.dumps(body).encode(),
                                 {'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=600) as r:
        c = json.load(r)['choices'][0]
    top = {t['token'].strip(): math.exp(t['logprob']) for t in c['logprobs']['content'][0]['top_logprobs']}
    p1, p2 = top.get('1', 0.0), top.get('2', 0.0)
    return c['message']['content'].strip(), (p1 / (p1 + p2) if p1 + p2 > 0 else 0.5)


def parse(ans):
    m = re.search(r'[12]', ans)
    return int(m.group()) if m else None


def main(argv=None):
    from neusymnav.objectnav.paper.vlm_verify import VlmVerifier
    from neusymnav.objectnav.instance_episodes import load_instance_set
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--crops', type=Path, required=True)
    ap.add_argument('--anchors', type=Path, required=True)
    ap.add_argument('--attr', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--limit', type=int, default=100)
    ap.add_argument('--seed', type=int, default=20261129)
    ap.add_argument('--split', choices=['dev', 'test'], default='dev')
    ap.add_argument('--server-bin', required=True)
    ap.add_argument('--model', required=True)
    ap.add_argument('--mmproj', required=True)
    ap.add_argument('--port', type=int, default=8713)
    ap.add_argument('--threads', type=int, default=8)
    ap.add_argument('--logprob', action='store_true')
    ap.add_argument('--exclude', type=Path, nargs='*', default=[])
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    texts = {e.goal_key: e.intrinsic for e in load_instance_set('iin_text', 'val', DEFAULT_HABITAT_DATA)}
    dev = set(json.loads((ROOT / 'configs/objectnav/splits/iin_text-val-dev.json').read_text())['dev_scenes'])
    attr = {r['goal']: r for r in map(json.loads, a.attr.read_text().splitlines())}
    rows = [r for r in map(json.loads, a.anchors.read_text().splitlines())
            if r['goal'] in attr and r['goal'] in texts and ((r['scene'] in dev) == (a.split == 'dev'))]
    used = {(x['goal'], x['distractor']) for p in a.exclude for x in map(json.loads, p.read_text().splitlines())}
    rng = random.Random(a.seed)
    rng.shuffle(rows)
    vlm = VlmVerifier(dict(targets={'x': ['x']}, prompt='', server_bin=a.server_bin, model=a.model, mmproj=a.mmproj,
                           port=a.port, threads=a.threads))
    vlm._ensure()
    out, done = a.out / 'pairs.jsonl', set()
    if out.exists():
        done = {json.loads(l)['goal'] for l in out.read_text().splitlines()}
    try:
        with out.open('a') as f:
            for r in rows:
                if len(done) >= a.limit:
                    break
                if r['goal'] in done:
                    continue
                free = [i for i, d in enumerate(r['distractor_ids']) if (r['goal'], d) not in used]
                if not free:
                    continue
                j = rng.choice(free)
                g = best_crop(a.crops / a.split / 'crops' / ('%s_%d.npz' % (r['scene'], r['goal_id'])))
                d = best_crop(a.crops / a.split / 'crops' / ('%s_%d.npz' % (r['scene'], r['distractor_ids'][j])))
                if g is None or d is None:
                    continue
                prompt = PROMPT.format(cat=r['category'].replace('_', ' '), text=texts[r['goal']].strip())
                t0 = time.perf_counter()
                (a1, q1), (a2, q2) = ask(a.port, [g, d], prompt), ask(a.port, [d, g], prompt)
                p1, p2 = parse(a1), parse(a2)
                score = (q1 + (1.0 - q2)) / 2                    # P(goal) in both orders
                if a.logprob:
                    vote = 'goal' if score > 0.5 else 'distractor' if score < 0.5 else 'tie'
                else:
                    vote = 'goal' if (p1, p2) == (1, 2) else 'distractor' if (p1, p2) == (2, 1) else 'tie'
                at = attr[r['goal']]['attr']
                sig = 'goal' if at[0] > at[1 + j] else 'distractor' if at[0] < at[1 + j] else 'tie'
                rec = dict(goal=r['goal'], category=r['category'], n=r['n'], distractor=r['distractor_ids'][j],
                           answers=[a1, a2], p1_first=round(q1, 4), p1_second=round(q2, 4), score=round(score, 4),
                           vlm=vote, siglip=sig, sec=round(time.perf_counter() - t0, 1))
                f.write(json.dumps(rec) + '\n')
                f.flush()
                done.add(r['goal'])
                print(len(done), rec['category'], vote, sig, rec['sec'], flush=True)
    finally:
        vlm.close()
    recs = [json.loads(l) for l in out.read_text().splitlines()]
    p = lambda k: round(float(np.mean([{'goal': 1, 'tie': 0.5, 'distractor': 0}[x[k]] for x in recs])), 3)
    summ = dict(pairs=len(recs), split=a.split, logprob=a.logprob, vlm_p_goal=p('vlm'), siglip_p_goal=p('siglip'),
                vlm_votes={k: sum(x['vlm'] == k for x in recs) for k in ('goal', 'distractor', 'tie')},
                agree=sum(x['vlm'] == x['siglip'] for x in recs),
                sec_median=float(np.median([x['sec'] for x in recs])) if recs else None,
                by_category={c: dict(n=sum(x['category'] == c for x in recs),
                                     vlm=round(float(np.mean([{'goal': 1, 'tie': .5, 'distractor': 0}[x['vlm']]
                                                              for x in recs if x['category'] == c])), 3))
                             for c in sorted({x['category'] for x in recs})})
    (a.out / 'summary.json').write_text(json.dumps(summ, indent=1) + '\n')
    print(json.dumps(summ, indent=1))


if __name__ == '__main__':
    main()
