#!/usr/bin/env bash
set -euo pipefail
if [[ "$#" -ne 3 ]]; then echo "usage: $0 CODE_DIR MODEL_DIR PYTHON_EXE" >&2; exit 2; fi
code_dir="$1"; model_dir="$2"; python_exe="$3"
[[ "$(uname -s)" == "Darwin" ]] || { echo "unsupported: macOS required"; exit 20; }
[[ "$(uname -m)" == "arm64" ]] || { echo "unsupported: Apple Silicon arm64 required"; exit 20; }
[[ -d "$code_dir" && -d "$model_dir" && -x "$python_exe" ]] || { echo "blocked: code/model/Python path missing"; exit 21; }
expected_code="1026564f418e633e885df349e42ccf31a0ea9884"
expected_model="9208353496b58eedc40f31e22296acefd80111ce"
[[ "$(cat "$code_dir/MUSE_UPSTREAM_REVISION")" == "$expected_code" ]] || { echo "blocked: code revision mismatch"; exit 22; }
[[ "$(cat "$model_dir/MUSE_MODEL_REVISION")" == "$expected_model" ]] || { echo "blocked: model revision mismatch"; exit 22; }
[[ -f "$model_dir/gpt.safetensors" && -f "$model_dir/s2mel.safetensors" && -f "$model_dir/bigvgan.safetensors" ]] || { echo "blocked: IndexTTS model weights incomplete"; exit 23; }
[[ -f "$(dirname "$0")/../../tts-engines/IndexTTS-2/WEIGHTS_LICENSE.md" ]] || { echo "blocked: Muse weight license evidence missing"; exit 24; }
"$python_exe" - <<'PY'
import importlib.util, json
required = ["mlx", "numpy", "torch", "torchaudio", "transformers", "safetensors",
            "omegaconf", "librosa", "soundfile"]
missing = [name for name in required if importlib.util.find_spec(name) is None]
print(json.dumps({"missing_dependencies": missing}, indent=2))
if missing:
    raise SystemExit(25)
PY
(cd "$code_dir" && "$python_exe" -m mlx_indextts.cli --help >/dev/null)
echo "STATUS=verified_runtime_preflight"
echo "REAL_SYNTHESIS=NOT_EXECUTED"
