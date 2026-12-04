#!/usr/bin/env python3
"""Text embeddings of LangMap instruction room names for open room-name grounding (journal L3-sequential 04/12).

The runtime has no text encoder, so every room name of the LangMap room-level episodes (all splits; "Tie: A & B" split into
its parts) is encoded offline with the B3 SigLIP2 model, with 3 fixed templates, plus the 8 KB room prompts. Also stores
SigLIP's logit scale and bias so that sigmoid(scale * cos + bias) (SigLIP's own image-text match probability) can be
computed from L2-normalised embeddings. The room name is part of the instruction the agent receives, not ground truth.

  HF_HOME=local-assets/models/b3/hf HF_HUB_OFFLINE=1 .runtime/clip-ov/bin/python tools/objectnav/l3/export_room_name_texts.py \
      --out configs/objectnav/l3/langmap-room-name-texts-v1.npz
"""
import argparse, json, sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src')); sys.path.insert(0, str(ROOT / 'tools/objectnav/instance'))
TEMPLATES = ('a photo of a {}.', 'a {}.', 'the inside of a {}.')


def names_of(room_name):
    n = room_name.strip()
    return [s.strip() for s in n[4:].split('&')] if n.startswith('Tie:') else [n]


def main():
    from attribute_study import Siglip
    from export_instance_texts import text_sha
    from neusymnav.objectnav.episodes import DEFAULT_HABITAT_DATA
    from neusymnav.objectnav.langmap_episodes import load_langmap_set
    ap = argparse.ArgumentParser(); ap.add_argument('--out', required=True, type=Path)
    ap.add_argument('--model-dir', type=Path, default=ROOT / 'local-assets/models/b3/siglip2-base-patch16-224')
    ap.add_argument('--kb', default='configs/objectnav/kb/nssearch-kb-v2.json')
    a = ap.parse_args()
    names = sorted({n.lower() for e in load_langmap_set('langmap_room', 'all', Path(DEFAULT_HABITAT_DATA)) for n in names_of(e.room_name)})
    kb_prompts = list(json.loads(Path(a.kb).read_text())['room_prompts'].values())
    texts = [t.format(n) for n in names for t in TEMPLATES] + kb_prompts
    model_id = json.loads((a.model_dir / 'meta.json').read_text())['model']
    enc = Siglip(model_id)
    emb = np.asarray(enc.texts(texts), np.float32)
    scale = float(enc.model.logit_scale.exp().item()); bias = float(enc.model.logit_bias.item())
    meta = dict(model=model_id, templates=TEMPLATES, names=names, kb_prompts=kb_prompts, logit_scale=scale, logit_bias=bias)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    np.savez(a.out, sha=np.asarray([text_sha(t) for t in texts]), text=np.asarray(texts), emb=emb, meta=json.dumps(meta))
    print('wrote %s: %d names %s, %d texts, logit scale %.3f bias %.3f' % (a.out, len(names), names, len(texts), scale, bias))


if __name__ == '__main__':
    main()
