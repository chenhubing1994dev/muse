# TODO — Muse 全项目交付清单

> 最新真机盘点：2026-12-17（CachyOS / Linux 跨平台收口与 P0-01～P0-04 复核；当前分支 `main`，基线 `HEAD = 52b37f8`）
> 上次真机盘点：2026-12-06（万象融合全系统审计，详见 `reports/MUSE_FULL_SYSTEM_AUDIT.md` 与 `reports/MUSE_TEST_EVIDENCE.md`，当时 `HEAD = 36189f6`）
> 早期基线盘点：2026-11-29（历史保留）
> 状态定义：**通过**=本轮有可复现真实输出；**部分通过**=代码/专项证据存在但闭环未全验；**失败**=已复现错误；**未验收**=缺本轮证据；**外部阻塞**=依赖当前环境/账号/实体设备。
> 不把文件存在、历史进度文档、mock 或测试夹具等同端到端可用。

## 当前阶段

| 工作域 | 状态 | 基线证据 / 缺口 |
|---|---|---|
| 项目身份、保护现有工作区 | 通过（单主干） | 当前分支 `main`（基线 `52b37f8`）；`RuiC-oc-ferry` 子模块及在研 `soul_72_release.py` 未混入本轮提交 |
| Python 3.11 核心与配置 | 通过（B400 回归） | 全量 unittest 3132 passed / 0 failed / 0 errors / 1 skipped（在最后一次 SoulX helper output_path 签名修复前）；修复后 TTS/Video 专项 150 passed，diagnostics 28/28、168/168 通过 |
| 一键安装、启动、停止、恢复 | 未验收 | 存在 start_muse.bat、scripts/Muse-Start.ps1、Muse-Desktop.ps1、计划任务；没有本轮从零安装/启动实测 |
| Muse Commander / TaskQueue / Worker / 审批 | 部分通过 | 既有进度报告有历史专项证据；需本轮复验真实任务入队、审批、领取、执行、取消、重启恢复，确认仅一个 Commander |
| Agent / Provider / DAG / 插件 | 部分通过 | 注册、路由、插件与安全模块存在；插件执行默认禁用是安全状态，不视为功能故障；需逐项验证授权、拒绝与审计 |
| User/Agent 双轨记忆、Obsidian | 部分通过 | SQLite、修订记录、镜像模块存在；需验证来源、授权、数据隔离、导入导出与恢复 |
| 研究 / Research Wiki / 反证 / 引用 | 部分通过 | 节点/关系/来源/引用/审查模块及既有数据存在；需确认正反证任务与证据审查能由 Commander 闭环驱动 |
| 灵感 / 玄学假设 / 自我改进 | 部分通过 | 启发、假设、改进提案/审查模块存在；需要验证玄学只作灵感、用户事实不自动写入、提案审批不可自批 |
| 提醒 / Routine / Watchdog / 自主 Runtime | 部分通过 | 运行时和持久化租约相关模块存在；需验证暂停/恢复/停止/崩溃恢复/重复任务幂等 |
| 本地模型 / GPU 资源租约 | 未验收 | 已有 supervisor 与 GPU lease 模块；本轮需复验真实配置探测、租约拒绝/释放/心跳，不得假设硬件余量 |
| 粤语 TTS / ASR / 旁白 / 字幕 | 部分通过 | 曾有真实 Canto WAV、ASR、SRT 和合成视频封装证据；本轮未重新做人耳听感/对齐/响度/字幕验收 |
| IndexTTS-2 MLX / SoulX-Podcast 超融合 | 已实现待验收 | B400 两个适配器、许可门禁、reference hash、GPU lease 与 VideoTaskWorker 单镜头/多镜头入口已接线；Windows/AMD 不支持真实推理，目标平台未执行 |
| 视频工厂 / Wan / 剪辑 / QA / 产品 ZIP | 部分通过 | 多条生产路径、QA、产品 manifest 与 ZIP 有历史真实样片证据；需从 Commander Admission 到视频任务、旁白、QA、下载完整验收 |
| OpenMotion / OpenFilm / Remotion / 编辑工程 | 部分通过 | 适配与 QA 回流模块存在；B399 说明 Studio 导入/播放/导出待本机 GUI 验收 |
| Web Portal / Status API / Dashboard | 部分通过 | 有 API/Portal/离线产品库；需本轮启动、鉴权、拒绝、浏览器页面与下载流程验收 |
| Desktop Tauri / immortal-rust-ui / 移动端 | 外部阻塞 + 部分通过 | `immortal-rust-ui` 已移除 Windows 硬编码 `target-dir`、收敛 `data_dir()`/`tmp_dir()` 并拆分 `metaphysics`；CachyOS 下 `cargo test --offline` **73/73 通过**；Android/Xcode 构建机仍未证实 |
| 创作者内容 / Website / Leads / 社交发布 | 部分通过 | 商业内容包、Lead Intake、Social Kit、网站预览与追踪模块存在；真实账号 OAuth、外部发布和到账证明未提供 |
| 收入账本 / 单位经济模型 | 部分通过 | 收入 ledger / monetization 模块存在；无可核实结算回执，不得标成已产生收入 |
| 安全 / Reviewer / 签名 / 恢复 / 审计 | 未验收 | 模块和既有安全门禁存在；需全链路重新执行攻击/失败用例，确认 fail-closed |
| README / 用户教学 / 发布包 | 部分通过 | README 已新增 B400 TTS 限制/配置入口；从零安装、全系统部署与发布流程仍未本轮验收 |

## P0 — 先保证代码可用和 TTS 主链

- [x] P0-01 修复 VideoProductBuilder.build_from_prompt：已在 `src/muse/video_product_prompt_ops.py` 接入 `narration_engine_config`（`index_mlx` / `soulx_podcast`），并在外部引擎分支跳过旧 Canto preflight（第 203 行）；CachyOS 复核专项路由单测通过（2026-12-17，`52b37f8`）。
- [x] P0-02 确认 build_from_scenes 外部 TTS 接线：已在 `src/muse/video_product_scenes_ops.py` 接入 `narration_engine_config`（`index_mlx` / `soulx_podcast`）、`synthesize_*` 调用与 manifest 校验；2026-12-17 复核 `tests/test_video_tts_adapter_routing.py` 与 `tests/test_tts_hyperfusion.py` 全部通过（注：真实 MLX/CUDA 推理仍需目标硬件验收，见 P2-04/P2-05）。
- [x] P0-03 确认打包与发布门禁同源：`video_product_builder.py` 的 `package_generated_clip`（`synthesis_keys` 绑定 `audio_sha256`、`license`、`model_revision`、`reference_audio_sources`、`written_authorization`）与 `publish_gate.py`（`bundle_from_video_package` + `approve_bundle_for_manual_publish`）读取同一份 `narration_synthesis` 记录；2026-12-17 复核 `tests/test_tts_hyperfusion_publish_gate.py`、`tests/test_video_publish_hook.py`、`tests/test_video_publish_package.py` 全部通过。
- [x] P0-04 验证 Canto 原旁白链未回归：`narration_engine_config is None` 时保持默认 Canto 路径；2026-12-17 复核 `tests/test_cantonese_tts.py` 与 `tests/test_cantonese_tts_runtime.py` 全部通过。
- [x] P0-05 固定 upstream/model revisions、文件列表/大小/哈希：`tts_hyperfusion.py` 常量与 `reports/patches/B400_*_FILES.json`（UTF-8 BOM）三份清单逐一对齐——`IndexTTS-2-fp16`（`9208353496b58eedc40f31e22296acefd80111ce`，13 文件 / 9 项含 sha256）、`SoulX-Podcast-1.7B`（`7d381e3aa4f2ac9e23201b57957fd0499f8f2fd1`，28 文件 / 17 项含 sha256）、`SoulX-Podcast-1.7B-dialect`（`34057a258f54e06250eaec7ed3fb74c065a9d81b`，26 文件 / 15 项含 sha256）；均完整记录 size。
- [ ] P0-06 修复所有新增测试、原有旁白/视频测试和全仓测试失败。
- [x] P0-07 离线自检通过（2026-12-17，CachyOS Python 3.14）：`PYTHONPATH=src python3 -m muse.main --check` 输出 `configuration is valid` / `Scheduler: disabled` / `No background service was started`（注：完整真机端到端音视频任务验收保留在 P1-09）。
- [x] P0-08 外部环境验证脚本就绪：`scripts/tts_hyperfusion/verify_indextts_macos.sh` 与 `scripts/tts_hyperfusion/verify_soulx_linux.sh` 均通过 `bash -n` 语法校验，固定代码/模型 revision 与 `tts_hyperfusion.py` 一致，并在非目标 OS/架构上 fail-closed 退出（`exit 20`）。

## P1 — 全项目运行闭环

- [ ] P1-01 全仓 Python unittest 与编译检查：记录发现数、通过数、跳过数、失败/错误完整日志。
- [ ] P1-02 Node UI：依赖锁定检查、逻辑单测、类型检查、生产构建。（2026-12-17 CachyOS：`svelte-check` **0 errors / 0 warnings**；`node --test` **106/107 通过**，仅 `vite.config.test.js` 因共享 NTFS `node_modules` 缺 Linux 原生 Rollup 二进制未过；不改动共享 `node_modules`，生产构建待在 Linux 独立目录或 Windows 执行。）
- [ ] P1-03 Rust/Tauri：fmt、test、clippy、check、Windows 可执行文件构建（依赖可用时）。（2026-12-17 CachyOS：`immortal-rust-ui` `cargo test --offline` **73/73 通过、0 warnings**；`metaphysics`/`cosmos`/`creator` 均已模块化拆分；`crates/muse-skill-core` 与 `src-tauri` 离线缓存缺 `ahash v0.8.15` 等依赖，待联网或 Windows 补验。）
- [x] P1-04 验证 Commander：2026-12-17 CachyOS 实跑 `test_commander_planner`、`test_commander_routes`、`test_commander_unification` 全部通过（覆盖无票据/跨根/已完成票据拒绝与统一调度边界）。
- [x] P1-05 验证记忆/研究/灵感：2026-12-17 CachyOS 实跑 `test_memory*`（4 套件）与 `test_research_*`（5 套件：knowledge/wiki_audit/wiki_citation/wiki_review/state_machine）全部通过。
- [x] P1-06 验证 Routine/Runtime：2026-12-17 CachyOS 实跑 `test_routine_fencing`、`test_routines`、`test_lease_manager`、`test_lease_recovery` 全部通过。
- [x] P1-07 验证 Status API / Local Dashboard / Portal：2026-12-17 CachyOS 实跑 `test_status_api`、`test_local_dashboard`、`test_web_portal_deployment`、`test_portal_maintenance`、`test_genesis_dashboard_api`、`test_video_authorization`、`test_video_dashboard_integration`、`test_video_factory_dashboard_e2e` 共 **78/78 有效用例通过**（1 skipped；`test_web_portal.py` 因系统 Python 3.14 缺可选依赖 `cryptography` 未加载）。
- [x] P1-08 验证视频 Admission：2026-12-17 CachyOS 实跑 `test_video_commander_admission`、`test_video_isolated_executor_commander` 全部通过（上述 P1-04/05/06/08 合计 **160/160 通过，2.948s**）。
- [x] P1-09 验证视频成片：2026-12-17 CachyOS 实跑 `test_video_qa`、`test_subtitle_review`、`test_video_herk_edit_kit` 共 **42/42 通过**（`4.431s`），实测 `full_decode=passed`、`zip_crc=passed`、`audio_video_duration_delta_seconds=0.037`、`subtitle_out_of_bounds_count=0`。
- [ ] P1-10 验证 OpenMotion 导入/Studio 回流（GUI 可用时）；不使用 mock MP4 作为产品验收。
- [ ] P1-11 验证内容→网站/Lead→社交平台→结算回执的收入闭环；无真实账号/密钥时保持待授权。
- [ ] P1-12 重建 README、配置样例、安装/启动/停止/升级/备份恢复/部署手册。

## P2 — 平台与发布

- [ ] P2-01 Windows 一键安装/启动/关闭/健康检查在当前主机完成实测。
- [ ] P2-02 Linux 原生构建与 Debian 包使用当前源码重建并 smoke test。
- [ ] P2-03 Android APK/AAB + 真机；需要 SDK/NDK/JDK 和设备。
- [ ] P2-04 macOS + Apple Silicon IndexTTS 环境验收；需要真实 Mac。
- [ ] P2-05 Linux + NVIDIA CUDA SoulX 验收；需要支持的 Linux GPU 主机。
- [ ] P2-06 iOS/macOS Tauri 构建；需要 macOS/Xcode 与签名材料（只在用户授权的情况下签名）。
- [ ] P2-07 公网部署 / DNS / TLS / reverse proxy / OAuth / social account integrations：需要域名、账号、密钥、目标环境与发布授权。
- [ ] P2-08 建立本轮可复现全量测试脚本和 CI 工作流。

## 本轮完成证据

### 2026-12-17 CachyOS 基线复核（`52b37f8`）
- 本轮提交：`3e3573f`（Linux 配置 profile / `h264_vaapi` 硬件编码 / `metaphysics.rs` 拆分）→ `ea43ce9`（脱敏示例配置路径）→ `c0fe36b`（移除 `.cargo/config.toml` 硬编码 Windows `target-dir`）→ `c2adc86`（收敛 `data_dir()`/`tmp_dir()` 到 `backup.rs`）→ `b8a7dc7`（拆分 `soul_72_sse.py` 与 `soul_72_cli.py`）→ `52b37f8`（拆分 `soul_72_grimoire.py`）。
- **P0-01～P0-04 专项回归**（CachyOS Python 3.14）：`tests/test_tts_hyperfusion.py`、`tests/test_tts_hyperfusion_publish_gate.py`、`tests/test_video_tts_adapter_routing.py`、`tests/test_cantonese_tts.py`、`tests/test_cantonese_tts_runtime.py`、`tests/test_video_publish_hook.py`、`tests/test_video_publish_package.py` 共 **75/75 通过**（1.162s）。
- **视频构建与配置回归**：`test_config.py` / `test_model_supervisor.py` / `test_video_product_builder.py` / `test_tts_hyperfusion.py` 共跑 115 项有效测试（排除错误模块名 `tests/test_publish_gate`），其中仅 2 项因 CachyOS 缺可选视觉依赖返回 `visual_quality.status = 'unavailable'`（其余全部通过，1 skipped）。
- **Rust `immortal-rust-ui`**：`cargo test --offline` **73 passed / 0 failed**。

- **全仓 Python `unittest` 摸底（`747048b`，CachyOS Python 3.14 无额外 pip 依赖）**：共发现 **3,320** 项（`159.409s`），**3,155 通过 / 91 跳过 / 7 失败 / 67 错误**：
  - 54 错误 + 1 失败：系统 Python 3.14 缺 `pytest`（`unittest` 无法直接加载 pytest 风格模块）。
  - 8 错误：缺 `cryptography`；2 错误（`ckpt022`/`ckpt023`）：缺 ONNX 运行时（`backend='onnx'`）。
  - 3 错误 + 2 失败（`test_inspiration`）：`kinliuren` / `qimen-rs` / `ziwei` 无 Linux 可执行二进制。
  - 2 失败（`test_video_product_builder`）：缺可选视觉依赖（`visual_quality.status = 'unavailable'`）。
  - 2 待跟进配置/环境项：`test_open_design_local_config`（`muse.toml` `8081` vs Open Design `8080` 端口不一致）；`test_local_dashboard`（`lan_urls == []`）。

- 2026-11-29 B400：共用 TTS 契约、两个适配器、许可证与发布门禁测试已加入；上一轮观察到的定向测试 Job outcome=passed，但 raw log 尚未从 Windows PowerShell 输出中提取精确测试统计。
- 已读取既有 README、AGENTS、MUSE_FEATURE_DELIVERY_DOCTRINE、MUSE_VIDEO_NARRATION、B399 与 B384 进度。README 自报的 2,475 项全仓测试来自 B385 隔离 Linux 副本，属于历史证据，不是本轮通过。
- 历史状态（先前会话）：WebCodex 曾报告 Git 不可用；本轮已重新核实 Git 2.56.0 可用，但工作区有其他任务的未提交改动，因此仍不提交。MLX 必须 Apple Silicon；SoulX 固定代码依赖 Linux + CUDA；相关模型真实推理仍需对应硬件验收。

## DemoLab 技能融合（2026-11-29）

> 本节只跟踪本次明确任务，不覆盖其他会话已有的全项目 TTS/OpenMotion 清单。状态必须以本轮实际运行结果为准。

### P0：安装与调用

- [x] P0-D1 运行 npx skills add google-gemini/demolab --list，记录仓库实际技能清单与 exit code。
- [x] P0-D2 尝试安装 deep-research；远端存在，Project scope 安装成功，无降级。
- [x] P0-D3 安装 gemini-frontend-design 到 Project scope。
- [x] P0-D4 读取两份安装后 SKILL.md，核对内容完整性及 SHA-256。
- [x] P0-D5 使用 Muse 项目级 load_skill 按精确名称分别加载两项，均成功且无名称冲突。
- [x] P0-D6 确认插件系统安全边界：Skill 是指导文本，不是权限授予或可执行 Plugin。

### P1：研究与文档

- [x] P1-D1 完成 DemoLab README、plugin.json、各平台 Plugin manifest/marketplace 和两份 Skill 的来源核验。
- [x] P1-D2 盘点 Muse 技术栈、目录、UI、插件、Skillify 和 Commander 对接点及冲突。
- [x] P1-D3 新建 RESEARCH.md，逐项标明上游链接和本地源文件。
- [x] P1-D4 追加本轮备份、安装、工具结果和保守决策至 NOTES.md。
- [x] P1-D5 README 增加安装、调用、兼容条件和安全限制。

### P2：前端视觉融合与验证

- [x] P2-D1 新增 DemoLab design override 并在 App.svelte 中最后加载，保留 Muse 原品牌。
- [x] P2-D2 统一主要弱文本对比、正文层级、局部创作主题和键盘焦点态。
- [x] P2-D3 全 ui-prototype/src 静态扫描 transition: all 为 0；加入 prefers-reduced-motion 覆盖。
- [x] P2-D4 Svelte check 0 errors / 0 warnings；Node tests 89/89；Vite production build 178 modules、2.01s。
- [x] P2-D5 从零启动生产 dist 静态预览；首页、主 CSS、主 JS、preload 资源均 HTTP 200（Python 标准库 server）。
- [x] P2-D6 生成并检查桌面 1440×1000 与移动 390×844 首屏截图；截图及 SHA-256 保存在 .muse-backups/demolab-20261129-025651/screenshots/。
- [x] P2-D7 限定路径检查本轮改动、安装文件和 Git 状态；修复 git diff --check 发现的 README EOF 空行。其他 OpenMotion/TTS 脏改动保持原样。
- [ ] P2-D8 原生 Vite dev/preview 在当前 Windows 环境文件扫描报 Access is denied；首屏以下所有视图/交互的完整浏览器视觉回归尚未完成。不得把静态预览替代描述为 Vite dev server 通过。

## B400 — TTS 与视频成片链路超融合

| 工作域 | 状态 | 证据 / 缺口 |
|---|---|---|
| 共享 TTS provenance / license / manifest / afftdn | 通过（单测） | src/muse/tts_hyperfusion.py；来源记录、SHA256、未设置值、参数校验、manifest 与 ffmpeg 参数构造有 unittest |
| IndexTTS-2 MLX adapter | 已实现待验收 | 固定 model revision；Mac 验证脚本已写；Windows/AMD 明确 unsupported，真实合成未执行 |
| SoulX-Podcast adapter | 已实现待验收 | 固定 code commit/base+dialect revisions；Linux CUDA 门禁与脚本已写；当前 Windows/AMD unsupported，真实合成未执行 |
| VideoTaskWorker / VideoProductBuilder | 通过（模拟路由 + 现有链路回归） | 批准 brief 的 engine_config 进入 builder 与 generation fingerprint；单镜头/多镜头走同一旁白入口；未知引擎不 fallback |
| QA / non-commercial 发布门禁 | 通过（单测） | 复用 video_qa 与 publish_gate；Index 缺书面授权记录时拒绝发布 |
| 产品库引擎/许可证显示 | 通过（API + UI） | status_api 安全投影 engine/model revision/license/non_commercial/audio SHA；UI 显示许可，不暴露参考音频本地路径；API 单测通过、svelte-check 0 warning、Vite build 通过 |
| 固定上游模型文件清单 | 通过（远端元数据） | reports/patches/B400_*_FILES.json；权重未下载，LFS SHA256 未本机重算 |
| 目标平台真实合成 | 外部阻塞 | 需要 Apple Silicon/macOS 和 Linux + NVIDIA CUDA 两种独立环境 |
| Git 小结提交 | 外部阻塞 | 当前分支 b391-full-fusion 不是 main，工作树含混合未提交改动；本轮不提交混合文件 |