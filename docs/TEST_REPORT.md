# Muse 万象融合计划 — 测试与真实端到端验收报告（2026-12-05）

## 1. 环境与基线保护
- **仓库根目录**：`D:\AI AGENT\Muse`
- **Git 基线**：分支 `main`，HEAD `8503dd3f8c59c20506151ad55cc1661fba2dc0a1`
- **开工前工作区变更**：`? tts-engines/CosyVoice`（已完整保留，未执行任何 `git reset` / `git clean` / 覆盖操作）
- **修改前备份**：`.muse-backups/wanxiang-20261205/`（含 `MANIFEST.json` 与 5 份原件 SHA-256 快照）
- **数据隔离**：全部端到端验收运行于 `artifacts/wanxiang-e2e-20261205/` 隔离工作区，未污染生产 `data/` 数据库。
- **本机工具链**：Python `3.11.9` (`D:\venvs\muse_dev`) + Python `3.14` (`.muse-canto-tts-py314`)、FFmpeg/FFprobe `8.1.1-full_build`、Node.js `24.20.0`、Cargo/Rust、ComfyUI `0.23.0` (`127.0.0.1:8188` 运行中)。

## 2. 单元测试与回归测试证据
- **执行命令**：
  ```powershell
  $env:PYTHONUTF8 = '1'
  $env:PYTHONPATH = 'src'
  D:\venvs\muse_dev\Scripts\python.exe -m pytest tests/test_wanxiang_fusion.py tests/test_status_api.py tests/test_autoresearch_adapter.py tests/test_daemon_lifecycle_integration.py -q
  ```
- **实测结果**：**`69 passed, 0 failed, 0 skipped, 0 warnings in 40.50s`**
  - `tests/test_wanxiang_fusion.py`：新增 4 项集成与单元测试全通过（能力生命周期 fail-closed 晋升、Autoresearch KEEP/DISCARD、一键出片 Commander DAG + FFmpeg QA + 经验回流、Status API 脱敏投影）。
  - `tests/test_status_api.py`：全通过（验证 `build_capabilities` 隐藏 `executable` 与不透明元数据，同时暴露安全生命周期字段）。
  - `tests/test_autoresearch_adapter.py`：全通过。
  - `tests/test_daemon_lifecycle_integration.py`：全通过（含全仓 `subprocess` 显式 `encoding="utf-8", errors="replace"` AST 守卫）。

## 3. 真实端到端验收证据（P0–P5）

### P0：一键出片标杆闭环（Commander → 粤语 ONNX 配音 → FFmpeg → 自动质检 → MP4/ZIP → Dashboard 播放与下载 → 经验回流）
- **入口模块**：`src/muse/one_click_video.py`（`run_one_click_video_via_commander`）
- **真实输入**：主题「`Muse 本地優先 AI 操作系統：一鍵出片與自動質檢閉環`」，平台 `douyin` (`9:16`, `1080×1920`, `24fps`)，语言 `zh-HK`
- **真实语音引擎**：本地离线 `typangaa/canto-tts-nano` ONNX (`fe17418a293d9be85685ddf750b0cfef9c88abb4`, Apache-2.0, `audio_sha256: 9a827dbf227c0e94b2f16891a38e464f79210334e60edec86578a068ae502876`)
- **产物目录**：`artifacts/wanxiang-e2e-20261205/full_e2e_ws_v5/data/products/bed75d62ada24b21a8f111b413c2895c/72c53aec01d5486b8c44/`
  - `video.mp4`：`6,311,281 bytes`，SHA-256 `07951dd1a3f3759dbb5f90c6bfcf73742fc7253f517a3ed3a735e7ba38d9f696`
  - `product.zip`：`9,707,453 bytes`，SHA-256 `e87b859c3060796d7c0c6ba78ccf300afc0d445aa60410e0b546e3cc6a6383c8`
  - ZIP 实测解压成员（CRC `testzip() == None`）：`README.md`, `narration/script.txt`, `narration/voiceover.wav`, `qa-report.json`, `storyboard.json`, `subtitles.srt`, `video.mp4`
- **自动技术质检（`muse.video_qa.inspect_video_file`）**：
  - `status`: **`passed`**（容器、视频流、音频流、分辨率 `1080×1920`、帧率 `24fps`、完整 FFmpeg 解码全项 PASS）
  - 音频指标：集成响度 **`-16.9 LUFS`**，真峰值 **`-1.5 dBFS`**，**`warnings = 0`**（0 黑帧、0 冻结帧、0 静音告警、0 削波）
  - 主观画质/听感诚实标记：`subjective_review_required = true`，`ready_to_publish = false`，`status = testing`
- **真实 Dashboard / Status API 播放与下载校验**（证据文件：`artifacts/wanxiang-e2e-20261205/dashboard_live_evidence.json`）：
  - `GET /api/v1/products`：**HTTP 200**，检出 `bed75d62ada24b21a8f111b413c2895c-72c53aec01d5486b8c44` 及完整粤语配音溯源信息
  - `GET /api/v1/products/.../video`（`Range: bytes=0-1023`）：**HTTP 206**，`Content-Range: bytes 0-1023/6311281`
  - `GET /api/v1/products/.../download`：**HTTP 200**，`9,707,453 bytes`，SHA-256 与磁盘清单完全一致
- **经验回流**：写入 `DualTrackMemory`（仅 Agent Track）与 `ResearchWiki`（`experiment` 节点）。

### P1：统一能力注册中心与生命周期状态机
- **改造模块**：`src/muse/capabilities.py`、`src/muse/status_api.py`
- **实测结果**：`sync_muse_builtin_capabilities` 真实探测本机能力并登记 **12** 项（`runnable: 11`, `production: 1`, `healthy: 12`）；未通过健康检查或测试证据的能力在 `promote_lifecycle` 中 fail-closed 拒绝晋升；`/api/v1/capabilities` 与 `/api/v1/system-dashboard` 返回脱敏生命周期聚合。

### P2：Autoresearch 自主实验闭环（KEEP / DISCARD）
- **新增模块**：`src/muse/autoresearch_runner.py`
- **实测结果**（全流程经 `MuseCommander` + `TaskQueue` + 隔离目录 + `ExperimentBridge` + `AutoresearchEvaluator`）：
  - **KEEP 实验**：真实闭式公式优化 vs 循环基准 → `decision=keep`，自动生成 `ImprovementStore` 提案 `fe7301a7188c4c62acb60d336ccbb8ed`（保持待审查状态，不绕过 `validate_and_promote()`）。
  - **DISCARD 实验**：指标劣化候选 → `decision=discard`，`proposal_id=None`，失败/弃用实验均完整保留并写入 Agent Track 经验。

### P4 / P5：Control Center API 与商业化门禁
- `GET /api/v1/system-dashboard`、`/api/v1/capabilities`、`/api/v1/products`、`/api/v1/improvements` 全部 **HTTP 200** 且均为真实数据库/磁盘实测数据。
- `Workflow C` 实测：`opportunity/produce/cost/bundle/revenue` 全 `succeeded`，`publish` 保持 `waiting_approval`（对外发布与付费默认关闭）。

## 4. 未解决问题与边界声明（2026-12-05 基线）
1. **主观画质与粤语听感验收**：自动质检仅覆盖技术指标（容器/解码/响度/黑帧/冻结帧），主观美学与粤语发音自然度需人工试看复核。
2. **本地 GPU 显存实时探测与 LM Studio**：`probe_host_resources()` 当前在 Windows/AMD 上仍将 `gpu_available_memory_bytes` 报告为 `None`（unknown），且 LM Studio (`:1234`) 未启动；ComfyUI (`:8188`) 在线，后续可将 ComfyUI 生成镜头接入 `one_click_video.py` 的视觉层。
3. **对外发布与真实付费**：按安全规则默认关闭，等待用户明确授权与外部凭证后再开启。

## 5. 2026-12-06 遗留项收口测试与真机隔离 E2E 验收

### 5.1 基线保护与备份
- **开工前现状**：分支 `main`，HEAD `8503dd3f8c59c20506151ad55cc1661fba2dc0a1`；工作区既有 5 处已改、4 处新增与未跟踪 `tts-engines/CosyVoice` 完整保留；未执行 `git reset` / `git clean` / `git commit`。
- **开工前回归基线**：上轮 4 个专项测试文件实测 **`69 passed in 40.30s`**（与上轮一致）。
- **修改前备份**：`.muse-backups/wanxiang-20261206/`（含 `MANIFEST.json` 与 10 份被改文件原件及 SHA-256）。
- **数据隔离**：全部实测仅写入 `artifacts/wanxiang-e2e-20261206/`（证据文件 `artifacts/wanxiang-e2e-20261206/e2e_evidence.json`），未触碰生产 `data/`。

### 5.2 单元测试与回归测试证据
- **原 4 个专项文件回归**：
  ```powershell
  $env:PYTHONUTF8 = '1'
  $env:PYTHONPATH = 'src'
  D:\venvs\muse_dev\Scripts\python.exe -m pytest tests/test_wanxiang_fusion.py tests/test_status_api.py tests/test_autoresearch_adapter.py tests/test_daemon_lifecycle_integration.py -q
  ```
  - 实测结果：**`72 passed in 44.20s`**（0 failed, 0 skipped, 0 warnings；原 69 + 新增 3 项覆盖人工复核闸门、ComfyUI 镜头源与回落、AMD 显存遥测与能力逐级晋升）。
- **叠加资源治理回归（含 `tests/test_resource_governor.py`）**：
  - 实测结果：**`81 passed in 44.19s`**（0 failed, 0 skipped, 0 warnings）。

### 5.3 真机隔离 E2E 验收证据（`artifacts/wanxiang-e2e-20261206/`）
1. **AMD 显存遥测（`src/muse/resource_governor.py`）**：
   - 主路径实测：`gpu_adapter_name = "AMD Radeon RX 6750 GRE 12GB"`，`gpu_total_memory_bytes = 12,837,945,344`（11.96 GiB），`gpu_available_memory_bytes = 12,032,634,880`（11.21 GiB），数据来源 `dxgi:IDXGIAdapter3.QueryVideoMemoryInfo`（无 WMI 4 GiB 封顶）。
   - 备选回退实测：`_probe_gpu_memory_registry_and_counter()` 返回 `total_bytes = 12,868,124,672`、`available_bytes = 10,234,003,456`、来源 `windows_registry_qwMemorySize+gpu_adapter_memory_counter`。
   - 失败闭环：单测验证主路径与回退均不可用时返回 `gpu_available_memory_bytes = None`、`gpu_memory_source = "unknown"` 并附原因。
2. **ComfyUI 可选镜头源与能力逐级晋升（`src/muse/capabilities.py` + `src/muse/one_click_video.py`）**：
   - `sync_muse_builtin_capabilities` 实测探测并登记 **14** 项能力：`muse.comfyui_shot_source` 探测 `:8188` 在线（`ComfyUI 0.23.0`，当前 `CheckpointLoaderSimple` 已装 checkpoint 数 = `0`），初始阶段 `registered`、`health = healthy`；`muse.lmstudio_local` 只探测 `:1234` 不启动，保持 `discovered` / `unavailable`。
   - 晋升守卫：未记录测试结果前直接 `promote_lifecycle("muse.comfyui_shot_source", "production")` 被 fail-closed 拒绝；记录测试证据后逐级晋升至 `runnable`；`/api/v1/capabilities` 返回 **HTTP 200** 脱敏视图。
   - 一键出片（`shot_source="comfyui"`）实测：`plan_id = vid-45f90475c289`，探测 `:8188` 无已装 checkpoint → 3 个分镜均自动回落 `pil_fallback`（完整记录 `fallback_reason`）→ 经同一 `quality_gate`（`-15.8 LUFS` / `-1.9 dBFS` / `0 warnings`）通过。
   - **未验证项**：因本机 ComfyUI 当前未安装 checkpoint 模型文件，真实 ComfyUI 扩散生图推理路径尚未在实机出图验证（仅通过可注入渲染器单测验证成功路径与同门禁质检）；下载模型须先征得用户同意。
3. **人工复核闸门（`src/muse/one_click_video.py` + `src/muse/video_product_builder.py` + `src/muse/status_api.py`）**：
   - 产物：`artifacts/wanxiang-e2e-20261206/ws/data/products/e4456fe52fae4e1a804d2ce8c2aab413/f8afaf442dd1492b8063/`
     - `video.mp4`：`5,709,086 bytes`，SHA-256 `cd30ef3fb367d3060c473f85a2e9761776264b3d720861624665ba197140a3ab`
     - `product.zip`：`9,153,086 bytes`，SHA-256 `ecfd101081cb0469fbb62a074247a923beecdd76f3ca504fbb8cc8ea3c62c25d`
     - `subtitles.srt`：SHA-256 `16915679dac3a1b553ba67f1ae345c44b1cf77781d9846312c927c78bba6cd37`
     - `review_package/voiceover.wav`：SHA-256 `fc1c49af725fa329867763b1c5c1fe612cf9f190d1025e5df084c855e4706976`
     - `review_package/review-package.json`：SHA-256 `48d32d1569c26b9c2f65a45d8cb1dd5153bb953ffc245ea77ad5259a4a64da6f`
   - 实时 Status API 校验：
     - `GET /api/v1/products`（批准前）：**HTTP 200**，`ready_to_publish = false`，`human_review.status = pending`
     - `GET /api/v1/products/.../human-review`：**HTTP 200**，返回 `video/subtitles/voiceover/checklist` 4 项工件元数据与 5 条检查项
     - `POST /api/v1/products/.../human-review/approve`（`agent:auto`）：**HTTP 403**（拒绝非人类审批）
     - `POST /api/v1/products/.../human-review/approve`（`user:muse-owner` + `APPROVE-HUMAN-REVIEW`）：**HTTP 200**，`ready_to_publish = true`，记录复核人/时间/结论
     - `GET /api/v1/products`（批准后）：**HTTP 200**，`ready_to_publish = true`，`human_review.approved = true`
     - `GET /api/v1/products/.../video`（`Range: bytes=0-1023`）：**HTTP 206**，`Content-Range: bytes 0-1023/5709086`
     - `GET /api/v1/products/.../download`：**HTTP 200**，`9,153,086 bytes`，SHA-256 与清单一致
4. **对外发布与真实付费门禁**：
   - `Workflow C`（`plan_id = 3472a3d8e0e05afe`）：`opportunity/produce/cost/bundle/revenue` 全 `succeeded`，`publish` 保持 **`waiting_approval`**，`receipts_ok = true`。

## 6. 2026-12-06 R3 人工批准加固、测试补齐与只读盘点验收

### 6.1 基线保护、备份与上轮夹具回标
- **开工前现状**：分支 `main`，HEAD `8503dd3f8c59c20506151ad55cc1661fba2dc0a1`；重跑原 4 专项测试 **`72 passed in 44.63s`**，叠加 `tests/test_resource_governor.py` **`81 passed in 44.35s`**（与基线完全一致）。
- **修改前备份**：`.muse-backups/wanxiang-20261206-r3/`（含 `MANIFEST.json` 与 12 份原件 SHA-256）；只读快照（`git_diff.patch`、`untracked_files.txt`、`all_files_sha256.json`）存入 `.muse-backups/wanxiang-20261206-r3/snapshot/`。未执行任何 `git reset` / `git clean` / `git stash` / `git commit`，`tts-engines/CosyVoice` 与生产 `data/` 完整未损。
- **上轮隔离产物修正**：`artifacts/wanxiang-e2e-20261206/ws/data/products/e4456fe52fae4e1a804d2ce8c2aab413/f8afaf442dd1492b8063/` 的批准记录已回标为 `test_fixture=true`、`real_human_approved=false`、`ready_to_publish=false`、`status="testing"`。

### 6.2 单元测试与回归测试证据
- **原 4 专项文件 + R3 新增 7 项测试**：
  ```powershell
  $env:PYTHONUTF8 = '1'
  $env:PYTHONPATH = 'src'
  D:\venvs\muse_dev\Scripts\python.exe -m pytest tests/test_wanxiang_fusion.py tests/test_status_api.py tests/test_autoresearch_adapter.py tests/test_daemon_lifecycle_integration.py -q
  ```
  - 实测结果：**`79 passed in 53.73s`**（0 failed, 0 skipped, 0 warnings；其中 `tests/test_wanxiang_fusion.py` 14 passed）。
- **叠加 `tests/test_resource_governor.py`**：
  - 实测结果：**`88 passed in 53.88s`**（0 failed, 0 skipped, 0 warnings）。

### 6.3 行为 → 测试名映射表
| 行为 / 风险点 | 对应测试名（`tests/test_wanxiang_fusion.py`） |
|---|---|
| 人工口令 scrypt 加盐哈希与非交互终端（非 TTY）拒绝代设 | `test_human_review_passphrase_scrypt_and_non_tty_rejection` |
| 伪造身份（`agent:` / 无前缀 / 空）、缺口令 / 错口令、跨源 `Origin`（403）、DNS rebinding `Host`（421）、缺自定义头 `X-Muse-Human-Review`（403）、非 JSON（415）、`test_fixture=true` 不计入真实批准 | `test_human_review_gate_rejects_fake_identity_missing_passphrase_and_cross_origin_csrf`、`test_one_click_video_pipeline_with_deterministic_audio` |
| 批准绑定 `video.mp4` / `subtitles.srt` / `voiceover.wav` 哈希，任一文件篡改后批准失效并阻断发布 | `test_human_review_hash_binding_invalidates_on_video_srt_or_wav_tamper` |
| DXGI 主路径、注册表 + 计数器回退、双失败 fail-closed `unknown` | `test_dxgi_primary_registry_fallback_and_double_failure_telemetry`、`test_amd_vram_telemetry_real_and_fail_closed_unknown` |
| ComfyUI 离线 / 0 checkpoint / 推理超时回落 `pil_fallback` 与成功路径过同一 `quality_gate` | `test_comfyui_all_fallback_reasons_and_success_path`、`test_comfyui_shot_source_success_and_pil_fallback_both_pass_same_qa_gate` |
| 能力生命周期拒绝晋升（未健康检查 / 无测试 / 测试失败）与逐级晋升 | `test_capability_lifecycle_rejects_failed_test_promotion`、`test_standard_capability_lifecycle_and_fail_closed_promotion`、`test_comfyui_capability_registration_and_stepwise_promotion` |
| Workflow C `publish` 未人工批准拒绝直接执行与拒绝 `agent:` 批准 | `test_workflow_c_publish_rejects_unapproved_and_agent_approval` |

### 6.4 真机隔离 E2E 验收证据（`artifacts/wanxiang-e2e-20261206-r3/e2e_evidence.json`）
- **成片产物**：`plan_id = vid-750c978a7171`，`2616b633534545189cea9cf88561ed82/f25591745d4045688bd0`（真机离线粤语 `canto-tts-nano` + ComfyUI 无模型自动回落 `pil_fallback` + FFmpeg QA `-16.0 LUFS` / `-1.5 dBFS` / `0 warnings`）：
  - `video.mp4`：`5,597,427 bytes`，SHA-256 `b041d7339aaf9cd9cbe0f9bc8899b3611eef439903c19d2110294e39b337aad1`
  - `product.zip`：`8,676,238 bytes`，SHA-256 `81045ad97a9a65a888ccf4ecc28493d44b6b2f9df2072ff62797ae7129f94f32`
  - `subtitles.srt`：`515 bytes`，SHA-256 `91e8b8c465b57bfe905157b50d99b4776ca47a6f6fc8cc439cc1fe35ca5ba25b`
  - `review_package/voiceover.wav`：`5,498,924 bytes`，SHA-256 `5e9ccff674148faa92d8776ebe01cb08257c5bd3a8c1d67f9f0bb86e04a5869b`
- **Status API 安全实测（仅监听 `127.0.0.1:51681`）**：
  - `GET /api/v1/products`（批准前）：**200**（`ready_to_publish=false`）
  - `GET /api/v1/products/.../human-review`：**200**（`ready_to_publish=false`）
  - `POST .../human-review/approve` 伪造 `agent:spoof`：**403**
  - `POST .../human-review/approve` 缺口令：**403**
  - `POST .../human-review/approve` 跨源 `Origin: https://evil.example`：**403**
  - `POST .../human-review/approve` DNS rebinding `Host: evil.example:...`：**421**
  - `POST .../human-review/approve` 缺 `X-Muse-Human-Review` 自定义头：**403**
  - `POST .../human-review/approve` 非 JSON `text/plain`：**415**
  - `POST .../human-review/approve`（`test_fixture=true` + 临时隔离夹具口令 + 自定义头）：**200**，`test_fixture=true`，`real_human_approved=false`，`ready_to_publish=false`（真实产物未由 Agent 标为已批准）
  - 哈希篡改实测：临时修改 `subtitles.srt` 后 `verify_human_review_binding` 返回 `valid=false`（`artifact_hash_mismatch`, `subtitles:sha256_mismatch`）；恢复后 `allow_test_fixture=False` 仍拒（`test_fixture_not_real_approval`）。
  - `GET .../video`（`Range: bytes=0-1023`）：**206**；`GET .../download`：**200**（SHA-256 一致）。
- **Workflow C 实测**：`plan_id = fef0f2ab732e130c`，`publish` 保持 `waiting_approval`，直调 `wf_c.publish` 与 `agent:auto` 批准均被拒。
- **ComfyUI 0.23.0 只读盘点（未下载模型）**：ROCm 后端（`pytorch 2.10.0+rocm7.14.0a20260603`、`AMD Radeon RX 6750 GRE 12GB`），checkpoint 路径 `D:\AI\ComfyUI-Rinsei\portable\ComfyUI_windows_portable\ComfyUI\models\checkpoints`（当前 0 模型），`D:\` 剩余 `160.69 GiB`。
- **未验证项**：真实 ComfyUI 扩散生图推理（等待用户授权下载 checkpoint）；真实用户口令交互设置与真实主观画质/粤语听感试看复核；外部平台自动发布与付费云端 API（均保持关闭）。

## 7. 2026-12-06 R4 快照补全、批准记录防伪（HMAC/指纹）、交互式 CLI 与隔离 E2E 验收

### 7.1 开工前基线与快照补全（还原演练通过）
- **开工前现状**：分支 `main`，HEAD `8503dd3f8c59c20506151ad55cc1661fba2dc0a1`；重跑 4 专项测试 **`79 passed in 54.11s`**，叠加 `tests/test_resource_governor.py` **`88 passed in 53.93s`**（与 R3 基线一致）。
- **全量内容快照与备份**：`.muse-backups/wanxiang-20261206-r4/`（`MANIFEST.json` + `SHA256SUMS.txt` + `files/` 完整副本），覆盖全部 **11 个变更/新增文件**（7 个已修改 + 4 个未跟踪新增：`one_click_video.py`、`autoresearch_runner.py`、`test_wanxiang_fusion.py`、`docs/TEST_REPORT.md`）；另将 R4 额外编辑的 2 个前端只读展示文件（`ui-prototype/src/lib/api.ts`、`ui-prototype/src/App.svelte`）备份至 `extra_before_edit/`。
- **还原演练**：将 `files/` 下全部 11 份副本解压还原至临时目录并逐文件比对 SHA-256，**11/11 全部一致**（`restore_drill.all_matched = true`）；未改 git 索引，未 `add` / `commit`，未跟踪 `tts-engines/CosyVoice` 与生产 `data/` 完整未损。

### 7.2 单元测试与前端类型检查证据
- **原 4 专项文件 + R4 新增 4 项安全与 CLI 测试**：
  ```powershell
  $env:PYTHONUTF8 = '1'
  $env:PYTHONPATH = 'src'
  D:\venvs\muse_dev\Scripts\python.exe -m pytest tests/test_wanxiang_fusion.py tests/test_status_api.py tests/test_autoresearch_adapter.py tests/test_daemon_lifecycle_integration.py -q
  ```
  - 实测结果：**`83 passed in 77.22s`**（0 failed, 0 skipped, 0 warnings；其中 `tests/test_wanxiang_fusion.py` 18 passed）。
- **叠加 `tests/test_resource_governor.py`**：
  - 实测结果：**`92 passed in 77.08s`**（0 failed, 0 skipped, 0 warnings）。
- **Dashboard 前端类型检查（`ui-prototype`）**：`npm run check` → **`svelte-check found 0 errors and 0 warnings`**。
- **R4 新增行为 → 测试名映射**：
  | 行为 / 风险点 | 对应测试名（`tests/test_wanxiang_fusion.py`） |
  |---|---|
  | 手改 `manifest.json`（即使三文件哈希与指纹匹配、伪造 HMAC 标签）发布复验被拒；修改 `notes` 亦破坏 HMAC | `test_r4_manifest_hand_edit_rejected_by_hmac_even_with_matching_hashes` |
  | 口令最短 12 位、`scrypt n=2^17` 落盘；改口令缺/错旧口令被拒；替换口令文件致指纹变化后旧批准 fail-closed 失效且禁止用旧指纹新批 | `test_r4_passphrase_file_replacement_and_rotation_require_old_passphrase` |
  | `set-review-passphrase` / `approve-review` / `verify-publish-auth` 非 TTY 均被拒；TTY 下展示三哈希 + 清单 + 指纹并完成 HMAC 签发与复验 | `test_r4_interactive_cli_non_tty_rejection_and_tty_happy_path` |
  | `POST .../human-review/approve` 默认关闭（HTTP 403 并提示 CLI 命令）；只读 GET 与 Dashboard 展示复核状态与 CLI 命令 | `test_r4_http_approve_endpoint_disabled_by_default_and_dashboard_cli_hint` |

### 7.3 真机隔离 E2E 验收证据（`artifacts/wanxiang-e2e-20261206-r4/e2e_evidence.json`）
- **成片产物（真机离线粤语 `canto-tts-nano` + ComfyUI 无模型自动回落 `pil_fallback` + FFmpeg QA `passed` / `0 warnings`）**：
  - `plan_id = vid-4043ddf4a16a`，产物目录：`artifacts/wanxiang-e2e-20261206-r4/ws/data/products/f3244a26db0042edaf37a49c1022cdaf/a88d46417f72416abf54/`
  - `video.mp4`：`5,674,206 bytes`，SHA-256 `d1fa154f5b7fd64bdebcfaaf5acde5f3bfd47269eaeb6bcdc8b16a3eda5f5b97`
  - `product.zip`：`8,872,459 bytes`，SHA-256 `6ac4ee05a304490dff940597fba5f40032cbed95c1fedcc590b7341e272af899`
  - `subtitles.srt`：`519 bytes`，SHA-256 `a4afa981c5305ed0188bcade22e7cbec60606da954d03510382ae1d79d5c1848`
  - `review_package/voiceover.wav`：`5,406,764 bytes`，SHA-256 `3a6d0e6e99f59dc8284c1912e6de343eee27d7618df1f9b5f4fee2f6f4cad332`
  - `review_package/review-package.json`：`2,520 bytes`，SHA-256 `2137b0119bf1241d2a498b42be595c3e48098060a7f20ec4c3661a0c4090f8c9`
  - **真实产物状态**：`ready_to_publish = false`，`human_review.status = "pending"`（未由 Agent 标记为已批准）。
- **实时 Status API（默认配置，`enable_http_human_review_approve=False`）**：
  - `GET /api/v1/products`：**HTTP 200**（`ready_to_publish=false`，`http_approve_enabled=false`，返回 `cli_approve_command`）
  - `GET /api/v1/products/.../human-review`：**HTTP 200**（`http_approve_enabled=false`，`publish_requires_passphrase_reverify=true`，返回 `cli_approve_command` / `cli_verify_command`）
  - `POST /api/v1/products/.../human-review/approve`：**HTTP 403**（`HTTP human-review approve endpoint is disabled by default; use the interactive CLI`）
  - `GET /api/v1/products/.../video`（`Range: bytes=0-1023`）：**HTTP 206**（`Content-Range: bytes 0-1023/5674206`）
  - `GET /api/v1/products/.../download`：**HTTP 200**（`8,872,459 bytes`，SHA-256 与磁盘一致）
- **实机非 TTY CLI 与独立夹具防伪实测**：
  - 非 TTY 执行 `set-review-passphrase` 与 `approve-review` 均返回非零退出码（`rc=1`）拒绝执行；
  - 独立夹具 `fixture_ws/` 实测 `scrypt n=131072 (2^17)` 耗时 **`0.306s`**；缺旧口令改口令被拒；手改 `manifest.json` 伪造 HMAC 返回 `valid=false (hmac_tag_mismatch)`；口令文件轮换后指纹变更（`6c39e192ed35cf0a...` → `377ef912f3f33845...`）返回 `valid=false (passphrase_fingerprint_mismatch)`；
  - `Workflow C`（`plan_id = 65ef081322b58c0a`）：`publish` 保持 **`waiting_approval`**。
- **未验证项**：分批 `git commit`（开关为否，未执行）；ComfyUI checkpoint 下载与真实扩散生图（开关为否，未下载）；用户本人在真实 TTY 终端设置口令、主观试看成片与粤语听感、交互批准及发布授权复验；外部平台自动发布与付费云端 API（均保持关闭）。
