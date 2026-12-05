#!/usr/bin/env bash
set -euo pipefail
if [[ "$#" -ne 4 ]]; then echo "usage: $0 CODE_DIR MODEL_DIR PYTHON_EXE base|dialect" >&2; exit 2; fi
code_dir="$1"; model_dir="$2"; python_exe="$3"; variant="$4"
[[ "$variant" == "base" || "$variant" == "dialect" ]] || { echo "blocked: variant must be base or dialect"; exit 2; }
[[ "$(uname -s)" == "Linux" ]] || { echo "unsupported: pinned SoulX runtime requires Linux + CUDA"; exit 20; }
[[ -d "$code_dir" && -d "$model_dir" && -x "$python_exe" ]] || { echo "blocked: code/model/Python path missing"; exit 21; }
expected_code="5ac9c0e1cfe596396200c7d38e3fd53b7b3fbf4b"
expected_model="7d381e3aa4f2ac9e23201b57957fd0499f8f2fd1"
[[ "$variant" == "base" ]] || expected_model="34057a258f54e06250eaec7ed3fb74c065a9d81b"
[[ "$(cat "$code_dir/MUSE_UPSTREAM_REVISION")" == "$expected_code" ]] || { echo "blocked: code revision mismatch"; exit 22; }
[[ "$(cat "$model_dir/MUSE_MODEL_REVISION")" == "$expected_model" ]] || { echo "blocked: model revision mismatch"; exit 22; }
[[ -f "$code_dir/LICENSE" && -f "$code_dir/cli/podcast.py" ]] || { echo "blocked: LICENSE or CLI missing"; exit 23; }
"$python_exe" - <<'PY'
import importlib.util, json, torch
required = ["torch", "torchaudio", "triton", "transformers", "s3tokenizer",
            "librosa", "diffusers", "accelerate"]
missing = [name for name in required if importlib.util.find_spec(name) is None]
ok = torch.cuda.is_available()
print(json.dumps({"missing_dependencies": missing, "cuda_available": ok}, indent=2))
if missing or not ok:
    raise SystemExit(24)
PY
echo "STATUS=verified_runtime_preflight"
echo "REAL_SYNTHESIS=NOT_EXECUTED"
