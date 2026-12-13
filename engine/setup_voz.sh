#!/usr/bin/env bash
# Instala o Kokoro (TTS de codigo aberto, via ONNX) e baixa a voz feminina pt-BR "pf_dora".
# Precisa de pypi.org, huggingface.co e us.aws.cdn.hf.co liberados.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)/assets/voz"
mkdir -p "$DIR"
python3 -c "import kokoro_onnx, soundfile" 2>/dev/null || pip install --break-system-packages -q kokoro-onnx soundfile
BASE="https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/resolve/main"
[ -s "$DIR/kokoro-q.onnx" ] || curl -fsSL "$BASE/onnx/model_quantized.onnx" -o "$DIR/kokoro-q.onnx"
[ -s "$DIR/pf_dora.bin" ] || curl -fsSL "$BASE/voices/pf_dora.bin" -o "$DIR/pf_dora.bin"
python3 - "$DIR" <<'EOF'
import sys, os, numpy as np
d = sys.argv[1]
v = np.fromfile(os.path.join(d, "pf_dora.bin"), dtype=np.float32).reshape(-1, 1, 256)
with open(os.path.join(d, "voices.bin"), "wb") as f:
    np.savez(f, pf_dora=v)
EOF
python3 -c "import kokoro_onnx; print('voz pronta')"
