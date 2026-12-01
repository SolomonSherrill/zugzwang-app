#!/usr/bin/env bash
# MAIA-0 B: Maia-3's environment in .work/maia0/ (never in the repository). MAIA.md "B. Setup and licences".
# Installs Python 3.12 (uv), the pinned Maia-3 inference code, PyTorch, ONNX Runtime, and the three released
# checkpoints at pinned Hugging Face revisions, and writes .work/maia0/weights.json (path, bytes, sha256 of each).
set -euo pipefail
MAIN=$(cd "$(git rev-parse --path-format=absolute --git-common-dir)/.." && pwd)
W="$MAIN/.work/maia0"
mkdir -p "$W/src" "$W/hf"
[ -x "$W/venv/bin/python" ] || uv venv --python 3.12 "$W/venv"
[ -d "$W/src/maia3" ] || git clone -q https://github.com/CSSLab/maia3.git "$W/src/maia3"
git -C "$W/src/maia3" checkout -q 1e13597c42d4858b7cfd7cfdae01e297263364b2
VIRTUAL_ENV="$W/venv" uv pip install --python "$W/venv/bin/python" torch==2.15.0 numpy==2.5.5 chess==1.11.2 \
  huggingface-hub==2.5.0 onnx==1.23.2 onnxruntime==1.32.0 onnxscript==0.7.2 scipy==1.18.1
VIRTUAL_ENV="$W/venv" uv pip install --python "$W/venv/bin/python" "$W/src/maia3"
HF_HOME="$W/hf" "$W/venv/bin/python" -I - "$W" <<'PY'
import hashlib, json, os, sys
from huggingface_hub import hf_hub_download
W = sys.argv[1]
PINS = {"UofTCSSLab/Maia3-5M": ("maia3-5m.pt", "b6559de2398d7140b985f28fd2c19fb5e47ddabe"),
        "UofTCSSLab/Maia3-23M": ("maia3-23m.pt", "51a0145a8178046f7de23119160b136672deeb2b"),
        "UofTCSSLab/Maia3-79M": ("maia3-79m.pt", "a107d6ceb7b298cb04ae1da4edffe2939858b894")}
out = {}
for repo, (fn, rev) in PINS.items():
    p = hf_hub_download(repo, fn, revision=rev)
    card = hf_hub_download(repo, "README.md", revision=rev)
    out[repo] = {"file": fn, "revision": rev, "path": p, "bytes": os.path.getsize(p),
                 "sha256": hashlib.sha256(open(p, "rb").read()).hexdigest(), "card": card}
open(os.path.join(W, "weights.json"), "w").write(json.dumps(out, indent=1))
print(json.dumps({k: (v["bytes"], v["sha256"]) for k, v in out.items()}, indent=1))
PY
