# Muse 视频上游项目超融合目录

核对日期：2026-12-01。所有仓库均以 reviewed commit SHA 固定；默认分支后续变化不会静默改变本目录的审查基线。

## 目标与边界

本目录把 8 个上游项目映射到 Muse 已有视频能力，优先复用现有模块，不复制第二套剪辑器、队列、任务账本或调度器。Muse Commander 仍是唯一调度与审批中心。已新增统一 VideoAdapter 接口与中文口播 Muse-native FFmpeg 降级适配器；上游仓库本身仍未整体复制、安装或声称全部可执行。

| 上游 | 固定审查版本 | 许可证 | 融合定位 | Muse 对应能力 |
|---|---|---|---|---|
| [OpenMontage](https://github.com/OpenMontageInc/OpenMontage) | `2e003e65fa99a0f329478a2c1cdcf26bc481933a` | AGPL-3.0 | 制片流程、创意门、阶段恢复、预算与 QA 的架构参考；未来仅考虑进程隔离 | `video_studio`、`video_product_builder`、Commander |
| [video-shotcraft](https://github.com/Vincentwei1021/video-shotcraft) | `28c4648da7ad101cfdce7dd0576d646dca8dc439` | Apache-2.0 | 镜头配方、Remotion 动效、节拍同步、帧 QA 方法 | `remotion_motion`、`cinematic_factory` |
| [ffmpeg-skill](https://github.com/kajisho5/ffmpeg-skill) | `2d5abe18aa211786783a1688da26e36931cd08f0` | MIT | 本地 FFmpeg 诊断/剪辑/量化验收；Muse 已有独立适配实现 | `ffmpeg_skill`、`video_qa`、`video_factory` |
| [drama-skills](https://github.com/zenstory-ai/drama-skills) | `4e8be04e40faa8b863c6caac6b72c1ebdf48c1f3` | MIT | 原著分析、人物/世界观、分集剧本、分镜和提示词方法 | `video_prompt_composer`、`story_bible`、`video_studio` |
| [chengfeng-videocut](https://github.com/Agentchengfeng/chengfeng-videocut) | `e6089ef285af452f74303ec2037b46baaed77950` | Apache-2.0 + 第三方例外 | 中文口播逐字稿审阅、修订围栏剪切、独立工作台候选 | `cantonese_asr`、`subtitle_review`、`video_editable_export` |
| [anything2explainer](https://github.com/Vincentwei1021/anything2explainer) | `e0b41732ec387a886de88acee491e67f1d0e3a10` | PolyForm Noncommercial 1.0.0 | 科普解说方法研究；商业生产默认阻断 | `research_pipeline`、`narration_generator`、`remotion_motion` |
| [OpenChatCut](https://github.com/0xsline/OpenChatCut) | `5d07cbad37c9ae25ab48579e55f39e2b729aa04a` | AGPL-3.0 | 可选独立多轨编辑器候选；不替换 Muse 产品账本/Commander | `video_editable_export`、Sidecar API |
| [Herk Edit Kit](https://github.com/nateherkai/herk-edit-kit) | `10511e5af86fc47756ea89803b397422e2d89284` | MIT（素材例外） | 去停顿、错误剪切、B-roll、字幕、节拍和音效方法 | `cinematic_factory`、`cantonese_asr`、`ffmpeg_skill`、`video_qa` |

## 许可证决策

- OpenMontage / OpenChatCut：AGPL-3.0 可用于商业场景，但须遵守 copyleft 义务。默认不 vendoring、不复制代码、不与 Muse 形成源码链接；后续只评估独立进程/本地 API 适配，并在分发或网络服务前专项审查。
- video-shotcraft / drama-skills：Apache-2.0 / MIT。若未来复制具体文件，必须保留版权、许可证和 NOTICE 等适用声明；当前只记录能力映射，不复制上游文件。
- ffmpeg-skill：MIT。Muse 已有 `src/muse/ffmpeg_skill.py`，其上游标识、42 类能力矩阵和 probe-first 适配已经存在；本轮不重复导入实现。
- chengfeng-videocut：根 LICENSE 为 Apache-2.0。固定 SHA 下 MODIFICATIONS.md / NOTICE.md / THIRD_PARTY_NOTICES.md 声明 HyperFrames 修改基线 0.7.54，但 apps/studio/package.json 实际依赖固定 0.7.60；这是需要上游解释/lockfile 复核的版本差异。第三方表还列出 GSAP Standard License、Mediabunny MPL-2.0、DOMPurify 双许可等；不得将项目根 Apache-2.0 扩展解释为全部依赖均 Apache。
- anything2explainer：固定 SHA 根 LICENSE 为 PolyForm Noncommercial 1.0.0，明确商业使用需事先取得作者授权；字体另受 SIL OFL 1.1。商业授权必须由 Muse 源码中已独立核验并固定的 Ed25519 权利方公钥验证。工作区内的 `licenses/trusted_author_keys.json` 不再作为信任来源，不能自我登记公钥；当前内置可信公钥集合为空，因此商业使用始终 fail-closed，直到获得官方公钥与对应签名授权记录。
- OpenChatCut：根 LICENSE 为 AGPL-3.0，package metadata 为 AGPL-3.0-or-later；src/agent/skills/NOTICE.md 说明内置改编技能来自 GPL-3.0-only 项目。整个项目保持外部进程隔离，禁止复制技能目录。
- Herk Edit Kit：根 LICENSE 为 MIT，但明确排除 AIS 品牌资产及示例项目材料；package manifest 引用 HyperFrames 0.7.109 与 GSAP 3.14.2，技能目录有独立第三方 NOTICE。只可按文件复核后考虑复用。

## 现有能力与缺口

Muse 已有 video_studio 的 12 个声明式制片 profile、Commander DAG 预览、cinematic_factory 的镜头导演/节奏/角色连续性/音频质量算法、ffmpeg_skill 的本地工具能力矩阵、video_factory 的 FFmpeg 合成、video_product_builder 的产品资产/验收链，以及粤语 ASR/TTS 与字幕审阅模块。本轮新增 muse.video_adapters.VideoAdapter、ChengfengVideoCutAdapter、TaskQueue 人工审批门、InitiativeStore 视频尝试/产品账本与 video_talking_head 产品下载 API 支持。

本轮把上游能力映射到这些既有模块，避免创建并行实现。以下仍不是已完成事实：上游 GUI 已安装、MCP 已连接、外部 CLI 已注册、任何新 Skill 已激活、剪辑任务已执行或生成了真实 MP4。

## 命令

```powershell
muse-video-fusion catalog
muse-video-fusion plan --pipeline talking_head
muse-video-fusion plan --pipeline animated_explainer --commercial --workspace .
muse-video-talking-head --workspace . --database <Muse当前TaskQueue数据库路径> prepare --input D:\\path\\to\\talking-head.mp4 --language cantonese
# Unchanged review: approve in Control Center. Edited review: use CLI approval to bind the edited SHA-256.
muse-video-talking-head --workspace . --database <Muse当前TaskQueue数据库路径> render --task-id <task-id>
# Existing Video Studio preview now includes the same upstream/license mapping
muse-video-studio plan storyboard.json --pipeline animated_explainer --commercial
```

muse-video-fusion 仍只输出目录/预览，execution=not_started 且 execution_eligible=false。口播工作台走独立 VideoAdapter 契约和 Muse TaskQueue；本地 ASR 模型、FFmpeg/ffprobe 或字幕滤镜缺失时明确降级/阻断。成品写入 InitiativeStore 产品账本，并由既有 Products API 暴露 download_path/video_path。P0/P1 定向测试共 45 项通过，FFmpeg 合成样片完成 ffprobe、A/V 同步与全片 decode 验收；真实语音识别、普通话模型、完整 unittest 与浏览器 Dashboard 验收仍未完成，详见 reports/VIDEO_INTELLIGENCE_P1_20261201.md。

## 供应链说明

本轮按注册表 SHA 读取八个仓库根 LICENSE，并核对可定位的依赖清单/第三方 NOTICE；没有 clone、安装依赖、运行上游代码或复制上游文件。审计发现 OpenChatCut Agent Skills 子目录 GPL-3.0-only，chengfeng HyperFrames 声明基线 0.7.54 与 Studio package 0.7.60 不一致；细节见当日 reports。上游 commit SHA 和许可证判读保留在 muse.video_upstream_fusion.UPSTREAM_CATALOG。仓库体积从约 4.7 MiB 到 460 MiB 不等，Muse 现有 Skill Fusion ZIP 上传上限为 8 MiB，因此不能把“大仓库整包导入”当作可行的统一接入方法；应按单个技能/脚本/接口做许可审查和最小适配。

## 2026-12-01 P2 Herk Edit Kit 固定 SHA 补充审查

固定提交 `10511e5af86fc47756ea89803b397422e2d89284` 的根 LICENSE 为 MIT，但明确排除 AIS Logo、品牌指南图片、品牌 tokens CSS 与部分示例项目内容；这些素材不得复用。`THIRD_PARTY_NOTICES.md` 说明 HyperFrames 为 Apache-2.0（附 `licenses/HYPERFRAMES-LICENSE`），GSAP 受 GreenSock Standard License 约束，字体仍由各自发行方许可，Vox/Kallaway/Infinite 只是审美参考。`licenses/PIPELINE-USE-PERMISSION.txt` 允许使用原始教学套件内容制作个人或商业视频，但不授予第三方软件、字体、素材、商标或肖像权。

同一 SHA 的 `package.json` 与 `package-lock.json` 一致：HyperFrames 0.7.109、GSAP 3.14.2、Playwright 声明范围 `^1.59.1`，lockfile 实际解析 1.63.0，Node >=22。Muse 不复制上游源代码/模板/素材，不安装 Herk 工作台；截至 2026-12-01，Herk adapter 尚未写入；2026-12-02 已实施 Muse-native clean-room adapter，详见下文和 `reports/VIDEO_INTELLIGENCE_P2_20261202.md`。

上一轮（2026-12-01）P1 收口中 A1 Git 基线、A2 完整 unittest、A3 Dashboard 浏览器、A5 本地粤语 TTS/ASR 真实指标因当时工作区不可观察而被阻塞；本轮（2026-12-02）的收口结果见下文及 `reports/VIDEO_INTELLIGENCE_P2_20261202.md`。

## 2026-12-02 P2 HerkEditKitAdapter

P2 已采用 Muse-native clean-room 实现；Herk 上游程序没有安装，`detect_available()` 明确报告“上游未安装，使用 Muse-native 降级实现”。没有复制 Herk 源码、AIS 品牌素材、示例项目、HyperFrames 或 GSAP。

新增 `src/muse/video_adapters/rendering.py`，供 Chengfeng 与 Herk 共用 FFmpeg 渲染、ffprobe/全片 decode QA、字幕时间轴映射、产品 ZIP/SHA/CRC；Chengfeng 原有 7 项适配器测试在重构后仍通过。新增 `src/muse/video_adapters/herk_edit_kit.py`，实现 plan/execute/verify 与 `muse-video-herk` CLI。Plan 只写 review package，临时 ASR 音频在系统临时目录使用后删除；B-roll 只给文字锚点，不生成素材。

剪切批准通过现有 TaskQueue，CLI 部分批准使用 `TaskQueue.approve(payload_hash=review SHA-256)` 绑定 review package；Dashboard 通用审批没有选择 decision ID 时只批准原始包，不会自动剪切。越界、重叠、篡改、拒绝均 fail-closed。产品继续写 InitiativeStore，并复用现有 `video_talking_head` Products API，无新增 Dashboard 页面。

## 2026-12-02 P2 closeout and P3 entry gate

A2 rebuilt the isolated test copy with the workspace's static outputs, test modules, `third_party/zhenyi-bazi-review`, and `.muse-test-deps`; all files were copied locally, with no downloads or installations. The final full suite ran 3,242 tests with 0 failures, 0 errors, and 0 skips. The four skips seen in the earlier incomplete copy were caused by omitted local provider files and were eliminated by copying those dependencies into the isolated copy.

A3 remains **blocked / partial acceptance**: local Chrome headless captured the static Dashboard prototype only. Control Center was not started; video playback and downloaded product ZIP SHA are N/A. Playwright was not installed because the authorization switch was not enabled.

A5 remains **needs_review**: three synthetic Cantonese TTS→ASR samples produced CER 10.71%, 20.00%, and 138.46% (min/median/max). There is no independent word-level timestamp ground truth, so timestamp deviation is N/A; the previous 39ms/109ms values are not valid accuracy measurements. No human sample was supplied. `models/whisper-large-v3` is absent, so Mandarin ASR remains blocked.

P2 multi-source revalidation initially exposed an AAC/container-duration tail: the old probe used the container's longest stream as the video timeline, causing a 47ms audio tail on a 24fps input. The renderer now uses the video stream duration and computes both A/V and output-duration limits as exactly one frame at the encoded output frame rate. Five local FFmpeg-generated inputs (24, 25, 30, 29.97fps and irregular VFR) all passed; pause-boundary error 13ms each, duration error and A/V delta within each output's one-frame limit, zero subtitle overflow, full decode passed, and ZIP SHA/CRC passed. Before/after regressions: talking-head 7/7, Herk 11/11, P1 four modules 45/45.

P3 entry gate: passed. A2 has no remaining failures/errors/skips; all P2 regressions are green; all five multi-source samples are within limits. A3's partial acceptance remains blocked but does not prevent P3 under the agreed gate.

## 2026-12-02 P3 Shotcraft scope and pre-registered thresholds

Scope is plan/review only: clean-room `ShotRecipe` plus frame-level QA using existing FFmpeg/ffprobe. No B-roll generation, no multi-track editing, no new rendering engine, no Dashboard page, and no MP4 render. Subject bounds are explicit recipe annotations; no object-detection model is assumed or downloaded. Review artifacts may be packaged into the existing InitiativeStore product ledger only after a TaskQueue approval bound to the exact review SHA-256.

Thresholds fixed before implementation:

- Composition safe area: normalized rectangle `[0.05, 0.05, 0.95, 0.95]`; a supplied subject bounding box outside any edge is a finding.
- Brightness: FFmpeg `signalstats` YAVG must remain in `[20, 235]` on 1fps sampled keyframes; each out-of-range keyframe is a finding.
- Blur: FFmpeg `blurdetect` mean score greater than `15.0` is a finding; non-finite/unavailable values are N/A, never silently treated as passing.
- Freeze: FFmpeg `freezedetect` at `n=-60dB` and `d=0.5s`; any detected freeze interval at least 0.5s is a finding.
- Scene changes: FFmpeg `scdet` threshold `10.0`; each score at or above 10.0 is recorded as a cut candidate.
- Keyframe sampling: 1 frame per second inside each recipe's source-time window; timestamps remain source-relative. All thresholds are reported alongside measurements.

## 2026-12-02 P3 Shotcraft implementation and verification

## 2026-12-03 阶段 1：隔离执行器（本地桩进程验证）

新增 `src/muse/video_isolated_executor.py` 与 `src/muse/video_isolated_executor_commander.py`，实现 `VideoCapabilityAdapter` 的 `detect/plan/run/validate/cleanup` 接口，并通过现有 `MuseCommander.register_handler()` + `AdapterHub` 注册为高风险任务；提交只创建 `waiting_approval` Ticket，不自动批准或派发。注册由 `VideoCapabilityRegistry` 显式完成，注册表保持内存态。执行器不 import 上游代码，只接受 Muse catalog 中存在的 upstream ID、精确 license 和固定 reviewed commit SHA；AGPL 必须声明 `external_process_only`。anything2explainer 商业用途只接受 Muse 源码内独立核验并固定的 Ed25519 权利方公钥；工作区信任文件不具备授权密钥注册权限。
执行前要求现有 TaskQueue Ticket 的 `video_execution_plan` 与本次 plan 完全相同，并消费绑定 plan SHA-256 的短时 approval credential；缺少、过期、撤销、payload hash 不匹配均在 Popen 前阻断。输入复制到每次独立 run 的 `input/`，子进程工作目录为 `output/`；运行时轮询输出目录，超出单文件/总量限制或出现 reparse point 时终止进程树；完成后只收集 allowlist 产物并记录 SHA-256。路径检查拒绝 traversal、绝对路径、符号链接及 Windows reparse point。Windows 平台另使用 AppContainer 无网络 capabilities 与每次运行的 ACL 边界：输入/运行时只读、输出目录可写；Job Object 设置并读回 CPU hard cap、进程/Job 内存上限及 ActiveProcessLimit；进程 suspended 创建、加入 Job 后才 resume。
Commander handler 要求现有 Commander AdapterHub task-scoped grant 与 TaskQueue 单次 approval credential；credential 绑定精确 plan SHA-256，消费时复核最新 human.decision，撤销即阻断。Commander 超时会发送 cancel_event，并在返回前最多等待 15 秒让 handler 完成子进程、AppContainer ACL/Profile 与 staging 清理；等待到期明确标记 `cleanup_wait=expired`，不会冒称清理完成。运行生命周期事件写入同一 TaskQueue Ticket 的 hash-chain event log；没有新建队列、审批、账本或调度器。降级必须同时由 plan 声明 `allow_degradation=true`、提供明确 `muse-ffmpeg` fallback plan，并由同一 plan hash approval 覆盖；否则不执行 fallback。
**平台边界：** Windows 真实 OS 隔离现已接入并由本机对抗测试覆盖：文件系统 ACL、loopback 网络阻断及隔离关闭对照组、Job Object CPU/内存/进程数限制、suspended launch 竞态、进程树终止、ACL/Profile 清理。AppContainer 不授予网络 capabilities；本轮验证了 loopback 阻断，不把它夸大为对所有系统网络路径的普遍证明。POSIX 平台仍不能证明等价的 OS 级文件系统/网络隔离与整个孙进程树清理，不能将 Windows 结论外推到 POSIX。八个上游仍未被执行或自动接入真实生产链，Registry 不持久化；真实上游商业使用还受各自许可证及第三方资产审查约束。
验证：阶段 1 八项目定向测试加 Commander 回归共 110 项，在 Python 3.11.9 与 3.14.5 均全部通过；包含真实本地 MP4 切片/转码/字幕、FFprobe、音频响度与全片 decode 验收。测试通过 WebCodex 的 PSMUX detached-window transport 执行；未运行真实上游代码、Gemini/Google API 或云端服务。


Implemented `src/muse/video_adapters/shotcraft.py` as a clean-room plan/review adapter. `ShotRecipe` records shot ID, camera-motion intent, normalized subject position/bounds, shot size, safe-area rectangle, duration, and source-time anchor. The adapter uses FFmpeg `signalstats`, `blurdetect`, `freezedetect`, and `scdet`; emits source-relative sampled keyframes, QA measurements, findings, and shot recommendations. Subject bounds are user/recipe annotations, not ML-detected boxes.

Pre-approval writes only JPEG analysis keyframes, `review.json`, and `qa-report.json`; no rendered MP4 and no product artifact are created. `execute()` is deliberately disabled. Approval validates the review and keyframe hashes, calls `TaskQueue.approve(payload_hash=review SHA-256)`, packages a review-only ZIP, verifies ZIP integrity, records the artifact with `InitiativeStore.record_product_artifact`, and completes the TaskQueue ticket. Rejection and tampering fail closed. No upstream code, branding, sample video, HyperFrames, or GSAP was copied; no dependency or model was added.

Known-answer fixture results: freeze interval 1.000–2.000s; scene-change scores 40.677 at 1.000s and 41.430 at 2.000s; black keyframe YAVG 16.0 (below the 20.0 floor); subject bounds right edge 0.98 exceeded safe-area edge 0.95. Separate box-blurred fixture measured blurdetect mean 27.711 (threshold 15.0). The frozen fixture's blur metric was N/A (non-finite), and was explicitly reported as N/A rather than passing.

P3 targeted tests: 11/11 passed, including damaged input, missing FFmpeg, duplicate prepare/approval idempotency, approval rejection, review/keyframe tampering, payload-hash binding, InitiativeStore ledger write, and proof that no MP4 is rendered. Final post-P3 isolated full suite: 3,253 tests, 0 failures, 0 errors, 0 skips (`Ran 3253 tests in 510.316s`, `OK`).

## 2026-12-02 视频产品输出路径与 Shotcraft 审批完整性加固

后续安全复核发现两类边界问题并已修复：

- Shotcraft 审批除验证 `review.json` 的 TaskQueue payload SHA-256 外，现在还会读取独立保存的 `qa-report.json`，将其规范化 SHA-256 与 review 内绑定的 QA 报告比较；缺失、不可读或不一致均 fail-closed，且在批准事件写入前拒绝。
- 新增共享 `rendering.safe_workspace_output_path()`：拒绝工作区外路径、路径穿越及任一层级的符号链接。Shotcraft、Chengfeng talking-head、Herk 产品输出均在 claim / 创建产品 staging 目录之前执行路径校验；initiative ID 与 Shotcraft task ID 同时限制为安全路径组件。
- 新增回归覆盖 Shotcraft 重复 QA 报告篡改，以及 Shotcraft、talking-head、Herk 三条链路的 products 父目录 symlink。symlink 测试确认工作区外目录没有写入，任务仍保持 queued / waiting_approval，未生成 MP4。

验证：视频安全与集成回归 71 项通过（0 failures / 0 errors / 0 skips）；其中 Shotcraft 13 项。全量隔离回归 3,259 项，0 failures、0 errors、4 skips；4 项均为需要本机 Node.js / reviewed Zhenyi-Bazi runtime 的真实上游引擎测试。未安装 Node.js 或其他依赖，因此这些测试明确保持 skipped，不宣称全量零跳过。隔离回归使用临时 workspace、HOME、用户目录及数据目录；没有访问真实产品库或用户数据库。

## 2026-12-03 阶段 1 补强：融合许可清单与 FFmpeg 受限执行

- 新增 src/muse/video_upstream_fusion_manifest.json，按八个已固定 commit SHA 记录主许可证正文、第三方组件许可证、商业使用边界、主要依赖、Muse 融合方式和禁用条件。OpenMontage 固定 requirements.txt 含 google-auth/google-genai/openai 等上游云端 SDK，清单明确禁止 Muse 本地执行安装或调用这些 SDK；Muse 只复用本地适配能力。Herk 根 LICENSE 的 MIT 与原 Python catalog 的扩展说明按 MIT（资产例外单列）兼容校验；组件例外仍保留在清单中。
- IsolatedVideoCapabilityAdapter 的计划校验和许可门控现在读取该 JSON 清单并校验 SHA、主许可证及 AGPL 隔离模式。商业任务必须明确提交 third_party_assets_reviewed=true 与 third_party_assets 数组；每项需有资产标识、许可证、商业许可结论、审核人和证据 URL。空数组表示已审查且本任务未使用第三方资产。anything2explainer 需要固定 SHA 绑定的作者签名授权，且公钥必须预先经独立官方来源核验并固定在 Muse 源码；工作区内的 trusted_author_keys.json 会被忽略。当前可信公钥集合为空，商业用途明确阻断，直到获得权利方官方公钥及对应签名授权记录。
- 新增 src/muse/ffmpeg_skill_sandbox.py，并由 muse.ffmpeg_skill.execute_sandboxed_media_job() 暴露。命令仅用 argv 数组和 shell=False；输入根目录与输出根目录白名单、reparse/symlink 检查、独立临时工作目录、协议白名单 file（响度分析另允许本地 pipe）、超时进程树终止、CPU/内存限制、日志限额/脱敏、输出文件大小限制、临时文件清理和成片发布前 ffprobe 检查。最终通过同卷硬链接原子发布，目标已存在时不覆盖。
- Windows 通过 Job Object 设置 CPU hard-cap 与进程/Job 内存上限，并使用 QueryInformationJobObject 读回 CPU 与内存配置；本机真实 MP4 测试确认 FFmpeg、FFprobe、EBU R128 三个子进程均已附加且配置读回一致。非 Windows 使用 RLIMIT_CPU/RLIMIT_AS 等平台限制，CPU 百分比仅在 Windows Job Object 上支持。
- 真实本地验收：FFmpeg 生成测试 MP4，Muse 受限执行器剪切/转码并封装 SRT 字幕，FFprobe 核验 H.264、320×240、时长、AAC 和字幕流；FFmpeg EBU R128 测得综合响度。反向覆盖输入白名单越界、输出路径穿越、非法操作、超时清理、商业资产未授权阻断。
- **Windows OS 隔离已实施并经真实对抗测试；非 Windows 等价隔离仍未实现。** Windows AppContainer 无网络 capabilities、ACL 文件系统边界与 Job Object 硬限制已由本机测试验证；loopback 网络阻断有真实对照证据，但不声称已穷尽所有系统网络路径。POSIX 仍不能证明同等隔离。八个上游项目的商业资产授权真实性是独立阻塞项，不能用自签测试密钥或本地 JSON 自我声明替代权利方信任锚。

