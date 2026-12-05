# SoulX-Podcast Muse 运行环境说明

- 源码 commit：`5ac9c0e1cfe596396200c7d38e3fd53b7b3fbf4b`，Apache-2.0；本目录保留该 commit 的完整 LICENSE。
- 基础权重 revision：`7d381e3aa4f2ac9e23201b57957fd0499f8f2fd1`。
- 方言权重 revision：`34057a258f54e06250eaec7ed3fb74c065a9d81b`。
- 当前源码 requirements 锁定 torch/torchaudio 2.7.1，包含 triton、onnxruntime-gpu 等；模型实现直接调用 `.cuda()`，README 安装目标为 Linux + conda + Python 3.11。Windows/AMD、CPU、MPS 不受此固定源码支持，Muse 返回 unsupported，不自动切换其他引擎。
- Muse 选择同步 `cli/podcast.py`，不使用 `api/main.py` 的 `/generate-async`，以免引入第二套任务队列。API 的 `/generate` 同步端点也不必常驻服务。
- 粤语使用 dialect 模型及 `<|Yue|>` 前缀；多说话人格式是 `{"speakers":{"S1":...},"text":[["S1","..."]]}`。仅允许 `<|laughter|>`、`<|sigh|>`、`<|breathing|>`、`<|coughing|>`、`<|throat_clearing|>` 等上游标签。
- 先在隔离 Linux + CUDA 环境部署固定 commit 与对应模型 revision，并在 code/model dir 写入 `MUSE_UPSTREAM_REVISION`、`MUSE_MODEL_REVISION` marker；将 LICENSE 保留在 code 目录。
- 从 Muse 根目录运行 `bash scripts/tts_hyperfusion/verify_soulx_linux.sh CODE_DIR MODEL_DIR PYTHON_EXE MODEL_VARIANT`。该脚本只做平台、CUDA、依赖、revision、LICENSE、CLI 检查，不真实合成。
