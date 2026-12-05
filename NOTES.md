# NOTES — Muse 全项目交付假设与工程记录

日期：2026-11-29
工作目录：<MUSE_ROOT>
项目分支快照：b391-full-fusion（PowerShell git branch --show-current 实测；不是用户指定的 main）
工作树：存在此前未提交改动；本轮未切分支、未 stash/reset/clean，也未提交混合改动。

## 保守假设
1. 此次泛化任务的验收范围以仓库当前 README.md、docs/VISION.md、AGENTS.md、docs/MUSE_FEATURE_DELIVERY_DOCTRINE.md 为项目契约；用户消息中项目说明字段仍是模板占位符，没有额外业务规格。
2. “全部功能正常”按用户可触发的完整垂直流程定义，不按模块/文件存在定义。没有证据就标记未验收。
3. Muse Commander 是唯一调度/授权中心；不得因本轮融合增加新队列、审批器、异步任务服务或旁路 GPU 调度。
4. Python 3.11 标准库是核心运行时；重依赖放隔离 venv/子进程。外部引擎必须固定源码 commit、模型 revision、LICENSE 与模型文件哈希。
5. Canto 仍是现有 Windows 可选粤语 TTS 默认链路；新引擎必须显式配置，失败时 fail-closed，不回退。
6. IndexTTS-2 的模型权重许可按模型卡标记 index-model-license / 非商业处理；MLX CLI 的 --quantize 只有 4/8/fp32，不能假设有 fp16 参数。
7. SoulX-Podcast 按固定源码审查到的 Linux + CUDA 路径处理；没有 NVIDIA CUDA 证据时不能标 ready。
8. 参考音频授权是调用者的声明记录。Muse 只核验路径、SHA-256、来源描述、声明状态与模型绑定，不判定法律文件是否真实或用户是否有法律授权。
9. ffmpeg afftdn 当前仅采用本机 ffmpeg -h filter=afftdn 读到的默认参数，状态为 uncalibrated；不得声称完成音质调校。
10. 不把测试 fixture、mock 字节、合成 MP4、云端隔离桩包装成真实模型合成或真实产品。
11. 对外发布、账号 OAuth、付费资源、域名/DNS、证书、代码签名和真实商业授权都需要用户持有的凭据/外部权利；本轮不伪造、不绕过。
12. 上一轮 muse-dev 终端窗口登记了其他任务，不动它。所有本轮脚本只使用隔离的 PSMUX 会话 muse-tts-b400。

## 已观察到的仓库事实

- README.md 顶部状态快照仍是 2026-11-24 / B390，已经落后当前 B399/B400 开发状态。
- pyproject.toml 声明 Python >=3.11；核心依赖仅 tzdata；speech/metaphysics/imaging/local-llm 等为可选组。
- start_muse.bat 要求 ui-prototype/dist/index.html 已存在，不会自行安装 Node 依赖或构建前端；失败时 exit 3。这不等于从零一键安装。
- scripts/Muse-Desktop.ps1 在 dist/EXE 缺失时可构建，但依赖现存 node_modules、Node 和 Rust/Cargo，并且 Cargo 用 offline。它不是零依赖安装器。
- docs/PROGRESS_B384_LINUX_NATIVE_CROSS_PLATFORM.md 记载历史 Linux 原生回归 2,475 tests、Node 66/66、Rust 15 passed；工作副本隔离于正式项目数据。
- 当前主机是 Windows，不允许运行 IndexTTS MLX 或声称 SoulX CUDA 成功；Mac/Linux 仅提供手动 preflight 脚本。
- 本仓库的真实 data/ 可能含正式记忆/任务/产品；全量测试必须优先临时 workspace/sandbox，不能对正式 DB 做可能写入的盲测。
- Git 命令/状态通道目前回报 git_unavailable。不执行 reset/clean/checkout，不宣称创建提交；交付采用 revision-fenced 文件写入、报告和验证日志。

## 本轮工程决策

- TODO 使用子系统级功能清单，后续用真实命令逐项更新状态。
- README 要保留原有所有内容，只修订过期快照并补充可信的安装/运行入口；不删除既有功能说明。
- 新 TTS 适配器在单镜头与多镜头路径共用同一合成/后处理/manifest/发布门禁合同，不能只支持一个 Builder API。
- 单镜头路径必须在 Wan GPU 生成前做 TTS 引擎配置与平台 preflight；不可先浪费 GPU，再因 TTS 不支持而失败。
- 视频产品必须将 engine / model_revision / license / non_commercial / parameters / seed / reference_audio_sources / audio_sha256 / gpu_resource_lease 保存进 manifest/ZIP，并让发布包桥接读取该记录。
- 新引擎不能跳过视频 QA、字幕/旁白 hash 验证、Commander Admission 或人工发布门。
- 当前不自动提交：Git 不可用是环境阻塞；如 Git 恢复，先读现状，再由独立工具执行本地提交，不能自动推送。

## 已知外部阻塞 / 暂缓

- Apple Silicon macOS 机器：IndexTTS MLX 运行、长文情绪听感、真实 speaker .npz 预计算。
- Linux + NVIDIA CUDA 环境：SoulX 模型下载、方言权重、多人播客真实合成与性能/音质评测。
- 用户提供/确认参考音频的来源和授权声明；不接受未授权音色克隆或冒充。
- 需要真实社交平台 OAuth/token、网站域名、TLS 证书、目标服务器/支付结算账号时才可以做真实对外发布/部署与收益核验。
- Android/iOS/macOS 构建分别需要 SDK/NDK/JDK/Android 设备或 Apple Xcode/macOS 设备与签名配置。

## DemoLab 技能融合记录（2026-11-29）

- 上游 google-gemini/demolab 的 README 与远端清单显示当前有两个目标 Skill：deep-research、gemini-frontend-design。原计划里的降级条件不成立，因此未执行降级，也没有伪造不存在的技能。
- 在隔离 PSMUX 会话 muse-demolab-fusion 中实际运行用户指定的 npx skills add google-gemini/demolab --list、两条 --skill 安装命令。CLI 三条命令均最终 exit 0；两技能安装为 Project scope，落到 .agents/skills/。
- 首次 npx 提示需要安装 skills@1.9.1；确认后等待原任务完成并通过 muse_dev.py recover 读取结果，没有重发同一安装命令。CLI 可选 find-skills 插件未安装。
- CLI 扫描摘要：deep-research 为 Gen Safe / Socket 0 alerts / Snyk Medium Risk；gemini-frontend-design 为 Gen Safe / Socket 0 alerts / Snyk Low Risk。此为 CLI 输出，不是独立审计结论。
- 两个安装后文件已实际读取；Muse 项目 load_skill 精确名称调用均成功。Skill 加载只返回指导，不授予权限，也不绕过 Commander。
- plugins/ 继续保持声明式、不执行第三方源码；skillify.py 继续管理成功运行后的技能候选、测试与人工批准；不新建队列或调度器。
- 已核实 Git 2.56.0 可用，当前分支 b391-full-fusion，HEAD 88250dbfb444b4150cd5587792be829ddb7d7096。工作区有其他 OpenMotion/TTS 会话正在产生的未提交改动，因此本轮不切分支、不 stash、不 reset/clean、不提交其他任务文件。
- 本文件较早段落和原 TODO 曾记载“Git 不可用”，那是先前会话的历史环境状态；本轮已重新执行 git --version / status，确认 Git 2.56.0 可用。由于当前工作区有其他任务的未提交改动，仍不提交任何文件。
- 本轮 7 个目标文件已在修改前做 SHA-256 校验备份：.muse-backups/demolab-20261129-025651/MANIFEST.json。只修改本轮独立目标文件；新增文件使用独立路径。
- 保守接入假设：.agents/skills/ 是 AgentSkills 提示/工作流目录；不将其当作可执行插件目录，不向 plugins/ 注入外部代码。兼容 Agent 可按技能名和 description 触发；WebCodex 运行时可使用项目级 load_skill 按精确名称载入。
- 研究按上游三个研究方向并行开展；因当前环境没有可用的专用 research 子代理，按上游 Skill 的直接研究回退规则读取 GitHub 原始文件及 Muse 源码，未宣称启动子 Agent。
- UI 改造采用追加设计层和最小样式替换，保留 Svelte 业务逻辑、API 轮询、Commander / 审批功能和原有导航。

## DemoLab 前端实测记录（2026-11-29）

- 前端源码改动：App.svelte 在 muse.css 和 bridge.css 后加载 design/demolab.css；新增统一校准层，沿用 Muse 曜石/铜金/玉色 token，统一支持文案字号、弱文字对比、主要控件 focus-visible，创作台配色回归主主题，并加入 prefers-reduced-motion。value-studio.css 两处 transition: all 已改为明确属性列表。
- 静态源码审计：ui-prototype/src 范围内搜索 transition: all / transition-all 返回 0 条；App.svelte 确认新增样式加载位于既有两个设计层之后。reduced-motion 已在新设计层覆盖，并在现有其他样式中保留。
- npm run check：svelte-check found 0 errors and 0 warnings，exit 0。
- npm test：89 tests，89 pass，0 fail，0 skipped，0 todo，exit 0。
- npm run build：Vite 7.3.7，178 modules transformed，built in 2.01s，exit 0。
- 原生 Vite 开发服务启动未通过：npm run dev 报 esbuild 无法读取 node_modules/svelte/src/internal/index.js（Access is denied）；Vite preview 又报 Cannot read directory ".."（Access is denied）。文件存在，当前 PowerShell 与 Node 可直接读取，ACL 显示读取权限正常；未删除 node_modules、未重装依赖、未放宽文件权限。额外关闭依赖自动发现的 CLI 尝试亦未成功。此问题当前仍属 Windows Vite/esbuild 文件扫描环境阻塞。
- 替代实启动：使用 Python 3.11 标准库 http.server 从 ui-prototype/dist 目录启动隔离静态预览服务；GET / 实测 HTTP 200，主 CSS、主 JS、modulepreload polyfill 三个资源均 HTTP 200。预览后已停止该服务。
- Chrome headless 截图实测生成：桌面 1440×1000，415425 bytes，SHA-256 ffac9dc0b3059be2a5a53319507a9a6e099cbd64a5e1d6045a123b7b2a085f53；移动 390×844，166888 bytes，SHA-256 9757da1217e5582a2edefc6064d6b05c601bb7d5752d02f71acee2ae8490f6e1。保存于 .muse-backups/demolab-20261129-025651/screenshots/。已检查首屏缩略图；未声称完成首屏以下所有视图/交互的逐项视觉审查。
- Git diff --check 初次只发现 README.md 末尾多余空行，已删除；最终复跑 exit 0。workspace review API 在并发脏工作区返回 metadata observation failed；本轮改用限定路径的 Git 状态/差异和源码读回检查，不对其他会话文件做 review/commit。
- 对新增 muted #a5acb7 与 ivory-dim #c0baad 做 WCAG 相对亮度比计算：muted 对 void/ink/panel 分别约 8.86:1 / 8.65:1 / 8.11:1；ivory-dim 对 ink/panel 约 10.24:1 / 9.60:1，均高于正文 AA 4.5:1。


## B400 TTS 超融合记录（2026-11-29）

1. 推文作者 @aronhouyu 的 40-step CFM / emo_alpha 0.25–0.30 / afftdn 体验仅为作者自述，不作为已验证听感或默认参数。
2. “声音：SoulX-Podcast”究竟指第二合成方案还是参考声音 unknown；Muse 选择把 SoulX 作为第二套本地 TTS 引擎，属于工程假设。
3. “双长段微情绪”含义 unknown。只支持上游可证的显式分段与逐段情绪参数，不宣称保证恰好两段或长段。
4. IndexTTS CLI quantize 只有 4/8/fp32；不虚构 fp16 参数。模型权重混合精度与 CLI quantize 参数是不同概念。
5. afftdn 只记录本机 FFmpeg 默认值，状态 uncalibrated；未凭推文猜 nr/nf/ad/fo。
6. 推文作者硬件与系统 unknown；SoulX 的 api/run_api.py 在固定 commit 不存在，真实 API 入口是 api/main.py；Muse 采用同步 CLI 子进程，不启用第二队列。
7. Hub 文件树 JSON 来自固定 model revision 的远端元数据；权重未下载、本机未重新计算 SHA256。不得把远端 LFS OID 描述为本机文件 hash。
8. Index MLX 真实合成必须在 Apple Silicon/macOS 验证；SoulX 真实合成必须在 Linux + NVIDIA CUDA 验证。当前 Windows/AMD 只验证 unsupported/fail-closed。
9. 本轮全量 unittest 3132 passed / 0 failed / 0 errors / 1 skipped；SoulX helper 的 output_path 漏参被 full-depth static diagnostic 捕获并修复，修复后 diagnostics 28/28、168/168 通过。
10. 当前分支 b391-full-fusion，不是 main；工作树存在先前任务改动。为保护其他任务，本轮不切分支、不 stash/reset/clean、不提交混合文件。