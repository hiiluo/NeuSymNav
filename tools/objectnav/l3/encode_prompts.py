#!/usr/bin/env python3
"""Encode a label_ns prompt set with the local SigLIP2 text tower into a separate .npz (prompts + embeddings), the same
way tools/objectnav/b3/export_texts.py does ('a photo of ' + prompt, L2-normalized, CPU). Does not touch the shared
model dir text bank. Offline only (no download: HF_HUB_OFFLINE=1).

  HF_HOME=local-assets/models/b3/hf HF_HUB_OFFLINE=1 .runtime/clip-ov/bin/python tools/objectnav/l3/encode_prompts.py \
      --prompts configs/objectnav/l3/label-prompts-v2.json --out configs/objectnav/l3/label-prompts-v2.npz
"""
import argparse, json
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModel, AutoProcessor

ap = argparse.ArgumentParser()
ap.add_argument('--prompts', required=True, help='json {class: [prompt, ...]}')
ap.add_argument('--out', required=True)
ap.add_argument('--model-dir', default='local-assets/models/b3/siglip2-base-patch16-224')
a = ap.parse_args()
spec = json.loads(Path(a.prompts).read_text())
texts = sorted({p for ps in spec['prompts'].values() for p in ps})
model_id = json.loads((Path(a.model_dir) / 'meta.json').read_text())['model']
model = AutoModel.from_pretrained(model_id).eval()
proc = AutoProcessor.from_pretrained(model_id)
tok = proc(text=['a photo of ' + t for t in texts], return_tensors='pt', padding='max_length')
with torch.no_grad():
    out = model.get_text_features(**{k: v for k, v in tok.items() if k in ('input_ids', 'attention_mask')})
tf = out if torch.is_tensor(out) else out.pooler_output
tf = (tf / tf.norm(dim=-1, keepdim=True)).numpy().astype(np.float32)
np.savez(a.out, texts=np.array(texts), emb=tf)
print('%d prompts -> %s (%s)' % (len(texts), a.out, model_id))
