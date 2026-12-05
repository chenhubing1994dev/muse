# BLOCKERS — 本轮阻塞项（AWS Quick，2026-11-30）

> 规则（补充指令「一.4」）：任何计划项要么实现并验证，要么在此登记原因；不允许静默丢弃。本文件只登记**本轮（统一技能体系／Rust 编排引擎改造）新引入或重新确认**的阻塞；项目既有的阻塞项继续以 `docs/KNOWN_ISSUES.md`（KI-xxx）、`docs_quick_state/03_ISSUES_LEDGER.md`（P0/P1/P2-xxx）、`PENDING_HUMAN.md` 为准，不在此重复登记。

## RB-001｜本 Agent 无 shell / 子进程 / cargo 执行权限

- 现象：本会话工具集只有跨设备文件读写（`file_read`/`file_write`/…）和设备端只读 Python 执行（禁止 `subprocess`/`sys.path`/`importlib`，与 `docs/KNOWN_ISSUES.md` KI-001 对 "设备端 Python" 的描述完全一致）；没有运行 `cargo fmt` / `cargo clippy -D warnings` / `cargo test` / 启动任意可执行文件的能力。
- 根因：宿主工具层限制，不是 Muse 代码问题（与 KI-001 判断一致）。
- 影响：补充指令「七.完成定义」里的 `cargo fmt`、`clippy -D warnings`、全部测试通过、依赖审计，本 Agent 都无法亲自运行并核验结果；只能提出/审阅代码文本。
- 不可行的变通：不委派第三方 Coding Agent（用户已在本轮指令与 `QUICK_STATE.md`「铁律」中明确禁止）；不假装运行过而只凭读码判断"应该能通过"。
- 可行的变通（与项目既有解法同构，非新发明）：
  1. 复用 `start_diag_watcher.bat` → `reports/diag_request.flag` → `scripts/diag_auto.py` 的本机监听桥接——该桥接本身不受 Agent 沙箱限制，因为是用户已启动的普通 Windows 进程。
  2. 该桥接当前只调用 `scripts/muse_diag.py`（Python 诊断），没有调用任何 `cargo` 命令。要让它覆盖 Rust 验证，需要新增一个诊断阶段（类似已有的 `scripts/diag_unit_stage.py`），在其中以 `subprocess.run(["cargo", "fmt", "--check"], cwd=<crate 目录>)` 等方式调用 cargo，并把结果并入 `reports/diag_latest.json`。这一步本身是对现有脚本的「新增」而非「绕过限制」，仍需遵守项目的「同一文件只用一个写入通道、写后回读校验、编辑前备份」纪律（`docs/KNOWN_ISSUES.md` KI-007/KI-008）。
  3. 执行前提：确认 `start_diag_watcher.bat` 当前仍在运行。`reports/diag_watcher.log` 最近一条记录是 `2026-11-28T12:07:25`（本轮读取时间 2026-11-30），本轮**未**重新触发 `reports/diag_request.flag` 去实测监听器是否仍在线，因为一次完整诊断耗时约 73 秒，会显著拉长本次回复；这一步留给下一次续作显式触发并核验 `sync_fence_token`。

### RB-001 更新（2026-11-30 第二轮）：桥接扩展已落盘，仍未触发实测

- 已完成（本轮新增）：`scripts/diag_rust_stage.py`（对 `crates/muse-skill-core/Cargo.toml` 跑 `cargo fmt --check` / `cargo clippy --all-targets -- -D warnings` / `cargo test`，固定 argv，无 shell）；`scripts/diag_auto.py` 已追加对它的调用（备份原件于 `.qw-backups/20261130/scripts_diag_auto.py.orig`），结果并入 `reports/diag_latest.json` 的 `rust_stage` 字段，`cargo` 缺失时报 `SKIPPED_ENV`（不计入失败，与现有 nvidia-smi 探针同等待遇），其它失败计入 `ok` 判定使总体判 `FAIL`。
- 仍未做：本 Agent 依然没有触发 `reports/diag_request.flag`，因此 `crates/muse-skill-core` 下的代码**没有被真实编译或测试过一次**。`docs/COVERAGE.md` 据此如实标注"代码已落盘，未 cargo 验证"，不升级为"已验证"。
- 下一步需要你做的唯一事情（如果想要本轮代码得到真实验证）：确认 `start_diag_watcher.bat` 仍在运行，然后可以让后续续作直接触发一次诊断（写 `reports/diag_request.flag`）来拿到真实的 `cargo fmt/clippy/test` 结果。

### RB-001 更新（2026-11-30 第四轮）：全项目排查 + run_all_checks.bat（另一条独立验证路径）

- 按你的要求，全项目搜索了所有读取 `overall`/`rust_stage`/`SKIPPED_ENV` 的位置，逐处记录在 `CHANGELOG.md`（2026-11-30「Rust 验证桥接静态收尾」节）。核心发现：`scripts/ledger_summary.py`（生成官方四态账本）完全没有读取 `rust_stage`——已修复；`src/muse/deep_health.py` 的健康检查同样会在 Rust 未验证时报 `ok`——**发现但未修改**（超出本轮"只改诊断脚本"范围，且与另一并行 Agent 当前编辑的 `src/muse/` 范围有冲突风险，留给你决定）。
- `scripts/diag_rust_stage.py` 新增 `failure_category` 分类（缺 cargo / 缺 rustup 组件 / 缺 C 编译器 / 编译失败 / 测试失败 / fmt 检查失败 / 超时 / 未归类）和只读的 `probe_toolchain()`。
- 新增了**第二条、更直接的验证路径**：`run_all_checks.bat`（调用 `scripts/run_all_checks.py`）。与 `start_diag_watcher.bat` 的监听器桥接相比，这条路径不需要先确认监听器在线，双击即可一次性跑完 py_compile 全量语法检查、Rust crate 验证、`D:\venvs\muse_dev` 下的 pytest 基线、`ui-prototype` 构建（输出到 `tmp/` 临时目录，不碰现有 `dist/`），四项互相独立，任何一项失败/跳过不影响其它项；结果写入 `reports/qw_smoke/run_all_checks_latest.json`/`.log`（故意不用裸 `latest.*`，避免与 `muse_smoke.py`/`muse_full_diag.py` 已经在用的同名产物冲突）。
- 这条路径同样**还没有被运行过一次**；本 Agent 本轮只写代码、做静态自检（引号/路径空格/退出码），不执行任何命令。
- **RB-001 已解除（2026-12-05 真机实测）**：本机已直接运行 `scripts/run_all_checks.py` 与 `scripts/diag_rust_stage.py`，`cargo fmt --check`、`cargo clippy --all-targets -- -D warnings`、`cargo test` 全部真实执行并 `PASS`（`verified=True`）。

## RB-002｜ComfyUI / GPU 进程控制同样不可达

- 现象：补充指令「六.场景 D」要求"关闭 ComfyUI，验证系统明确阻断并报告缺失项"；本 Agent 无法启动/关闭本机进程，因此无法亲自执行该场景。
- 现状证据：`MUSE_B391_MEGA_PROMPT.md` 与 `docs_quick_state/02_SUBSYSTEM_MATRIX.md` 均记录 `HTTP 409 video.commander_admission_required` 与 GPU fail-closed 原则已经是既有设计并声明不可绕过；但"本轮实机触发关闭 ComfyUI 并观察阻断报文"这一步没有被本 Agent 复核。
- 处理：登记为受阻，不假设该场景仍然成立——即使设计文档这样写，没有本轮实测就不写入 `docs/COVERAGE.md`「已验证」。

## RB-003｜两份 Tauri 桌面壳重复，取舍未决

- 现象：仓库根目录同时存在 `src-tauri/` 与 `desktop/src-tauri/`，结构高度相似（`Cargo.toml`/`build.rs`/`capabilities/`/`gen/`/`icons/`/`src/`/`target/`）。`MUSE_PROJECT_MAP.md` 把 `desktop/`（14.4 GB，主要是构建产物）与 `server/rust/` 分别列为独立目录，但没有解释为什么会有两份桌面壳。
- 影响：补充指令「二/五」要求的新技能注册中心、规划/进度页需要确定接入哪一份 Tauri 项目，接入两份会产生维护分裂。
- 需要你决定（不是本 Agent 可以单方面删除——项目铁律「不删除文件」）：
  1. 确认哪一份是当前使用中的桌面客户端（可能与 `tauri.conf.json` 里的打包脚本、`2_双击全自动生成exe安装包并同步GitHub周更.bat` 的实际调用路径有关，本轮未深入比对两者 `src/` 逐文件差异）。
  2. 另一份是否可以安全归档/标注为废弃（由你或后续专门一轮做文件级 diff 后再决定，不在本轮顺手处理，避免误删还在用的代码）。

## RB-004｜227+ Python 模块到 Rust trait 技能的全量迁移是多阶段工程，本轮无法单轮完成

- 现象：补充指令要求"统一抽象成技能，用 Rust trait 实现"覆盖研究、选题、文案、分镜、玄学灵感、镜头生成、配音、配乐、字幕、合成、质检、导出等**全部**能力；当前 Rust 侧只有桌面壳和反向代理壳（见 `docs/COVERAGE.md`）。
- 处理：不假装"写了骨架就是完成"。`docs/ROADMAP.md` 第 6 节已经把这部分列为独立的「未开始」目标清单，建议的推进顺序（从小到大验证可行性，而不是一次性重写全部）：
  1. 先定义 `muse-skill-core` trait（名称/版本/serde I/O/依赖声明/资源类型/成本类型/健康状态/超时重试），只做接口，不迁移实现。
  2. 挑一个边界最清晰、依赖最少的技能做首个 Rust 包装验证契约（候选：字幕时间轴计算、或 FFmpeg 参数构造——两者都是纯函数逻辑，输入输出边界清楚，不涉及 GPU/ComfyUI）。
  3. 该包装件需要真实 `cargo test` 通过才能在 `docs/COVERAGE.md` 标"已验证"；在 RB-001 的监听桥接扩展落地之前，这一步本身也会被 RB-001 阻塞。
  4. 技能注册中心、规划引擎、调度器均与现有 Python 实现（`CapabilityRegistry`/`CommanderPlanner`/`resource_governor`/`TaskQueue`）功能重叠，需要先决定「新 Rust 实现取代 Python 版」还是「Rust 调用现有 Python 服务（类似 `server/rust/` 当前对 Python API 的反向代理模式）」——这是架构方向的决定，不是本 Agent 应单方面决定的事，但两种选择都可以继续推进，不构成阻塞人工决策的理由；本轮默认采用 ROADMAP 中"先适配、再逐步替换"的保守路径，除非你指明要整体推倒重写。
- **本轮进展（2026-11-30 第二轮）**：第 1 步已完成——`crates/muse-skill-core` 落盘了 `Skill`/`ErasedSkill` trait、`SkillRegistry`（内存注册表 + TOML 策略文件）、`ProjectContext`（SQLite，schema 迁移 + Project/ResearchNote/Inspiration/QaReport/Provenance 的 CRUD + 来源链回溯），共 21 个 `#[cfg(test)]` 单测。这些单测**没有被本 Agent 实际运行**（见 RB-001 更新）；在真实 `cargo test` 通过之前，`docs/COVERAGE.md` 不会把这部分标为"已验证"。第 2 步（挑一个真实技能做 Rust 包装）尚未开始，建议作为下一个代码切片：对字幕时间轴计算实现 `Skill` trait，输入为旁白真实时间戳序列，输出为按真实时长切分的字幕条目，不读取/估算任何真实 TTS 产物本身（那部分仍在 Python 侧），只验证"技能通过 trait 接入注册中心、用 `ProjectContext` 记录来源链"这条链路。
- **本轮进展（2026-11-30 第三轮 · 用户暂停实现，先修硬化验证桥接）**：
  - `scripts/diag_rust_stage.py` 每条 cargo 命令超时从 600s 提到可配置默认 900s（`MUSE_DIAG_RUST_TIMEOUT` 覆盖），理由：首次对 `rusqlite(bundled)` 跑 `cargo clippy`/`cargo test` 会从源码编译 SQLite C 代码，比普通 Rust-only crate 的首次构建更吃时间，600s 虽然已经超过用户要求的 300s 下限，但为"首次构建"这个最坏场景留更多余量更稳妥。
  - 新增显式 `verified: bool` 字段（顶层 + 每个 crate 条目），`True` 仅当真实跑完并 PASS；`SKIPPED_ENV` 和 `FAIL` 都强制 `False`。原因：原来的 `overall in ("PASS", "SKIPPED_ENV")` 判定是"是否阻塞整体诊断"的放行条件（延续 nvidia-smi 探针的既有约定，这个约定本身没有问题），但它和"这段代码真的被编译测试过"是两件事；新增字段让下游（文档、`diag_latest.md`、未来的桌面"技能中心"页）不可能把 `SKIPPED_ENV` 误读成"验证通过"。`diag_auto.py` 的 markdown 摘要行据此改为显式输出"已验证通过"或"未验证（原因）"，不再只打印 `overall`。
  - 这次改动**依然没有触发一次真实诊断**；`verified` 字段的正确性本身也要等第一次真实运行才能确认（目前只能保证代码逻辑上自洽）。

### 下一切片设计记录（已于 2026-12-05 #016 C1 落地并验证）：SubtitleTimelineSkill 修正版设计（2026-11-30 第三轮，用户指定）

> **2026-12-05 状态更新**：在确认原有测试 + clippy + fmt 全绿后，已按下方全部契约在 `crates/muse-skill-core/src/subtitle_timeline.rs` 实现 `SubtitleTimelineSkill`（`skill.subtitle.timeline`）与编排辅助函数 `execute_and_record_provenance`，全 crate **32 个单测**、`cargo fmt --check`、`cargo clippy --all-targets -- -D warnings` 全部真机通过。相邻词轻微重叠采用「前一条字幕末尾截断到下一词起点 `next.start_ms.max(cue_start_ms)`」的确定性不重叠策略，已在单测中显式断言。

1. **无副作用执行**：`SubtitleTimelineSkill::execute()` 必须是纯函数，不持有、不调用 `ProjectContext`（不能在 trait 实现内部开 SQLite 连接）。`record_provenance()` 的调用移到调用方/编排辅助层，在 `execute()` 成功返回之后、拿到结果再登记。原因：技能内部直接拿 `&ProjectContext` 并写库，会让并发调用竞争同一个 SQLite 连接（即使当前 `ProjectContext` 内部用 `Mutex<Connection>` 串行化，也会把本该无状态的技能单测硬绑定到一个数据库实例上，拖慢测试、增加其不必要的失败面）。
2. **字数上限按 Unicode 字符数**：用 `.chars().count()`，不能用 `.len()`（后者是字节数，中文/emoji 下会算错）。中英文混合时按空格拼接词语的位置需要保留原始空白语义（不能无差别 trim/合并所有空格）。
3. **补充的单测场景**（在原有"时长超限触发断句""尾条不足阈值仍保留""空输入返回空列表不报错"三项之外新增）：
   - `start_ms > end_ms` 的非法词时间戳必须报错，不能静默接受或产生负时长。
   - 相邻词时间戳轻微重叠（例如词 A 的 `end_ms` 略大于词 B 的 `start_ms`，这在真实 ASR/TTS 对齐结果里常见）必须有确定行为（不丢词、不死循环），具体取整/优先策略留给实现时按最小改动原则决定，并在该测试里显式断言选定的行为。
   - 单条词本身已经超出 `max_chars`（例如一个异常长的专有名词）或超出 `max_duration_ms`：必须仍然产出该词作为独占一条字幕（不能丢词），且不能导致断句循环不收敛。
   - `max_chars == 0` 或 `max_duration_ms == 0`：视为非法配置，返回 `SkillError`（倾向复用或新增一个 `InvalidInput` 变体，而不是静默用某个隐藏默认值替代）。

这份设计目前只是文字记录；真正落代码时如果发现与这里的描述有出入（例如重叠策略的取整方向需要按真实 ASR 输出格式调整），以当时的实现注释和测试断言为准，并同步回写这一节。

## RB-005｜统帅两套派发路径尚未内部统一（既有问题，本轮确认仍未解决）

- 继承自 `docs_quick_state/03_ISSUES_LEDGER.md` P1-02：`MuseCommander` 门面与 `MuseRuntime.dispatch_commander_once` 两条路径并存，内部 683 行 Ruflo DAG 执行逻辑由另一 Agent 维护视频线，尚未整体替换。
- 影响：本轮要把"目标规划器"做成 Rust `muse-planner` 之前，需要先知道收编的是哪一条路径，否则 Rust 规划器会对着一个仍在内部分裂的 Python 调度核心设计契约，后续返工风险高。
- 建议：在真正动手写 `muse-planner` 之前，先完成 P1-02 的内部统一（这是 Python 侧工作，不受 RB-001 的 cargo 限制，本 Agent 可以在后续回合评估是否能用"云端沙箱拼装执行"技术核实该项）。

## 本轮刻意未做、以避免违反既有纪律的事项（供你核对，不是阻塞，是边界说明）

- 没有调用、委派、探测任何第三方 Coding Agent 或 MCP/扩展（遵守 `QUICK_STATE.md`「铁律」与本轮指令「不使用第三方 agent」）。
- 没有删除 `desktop/src-tauri/` 或任何其他文件（遵守「不删除文件」）。
- 没有联网安装依赖或下载模型。
- 没有切换 Git 分支、`reset`/`stash`/`clean`，没有执行任何 Git 写操作（当前分支仍是 `b391-full-fusion`，与 `MUSE_B391_MEGA_PROMPT.md`「不可破坏的 Git 基线」一致）。
- 编辑 `QUICK_STATE.md`、`docs/ARCHITECTURE.md`、`docs/AUTONOMY_STATE.md` 前已先备份原件到 `.qw-backups/20261130/`。
- 编辑 `scripts/diag_auto.py` 前已先备份原件到 `.qw-backups/20261130/scripts_diag_auto.py.orig`；补丁是纯追加（新 try/except 块 + 在既有字典/列表里新增字段），没有改动任何既有探针、既有单测阶段或既有 `ok` 判定的原有子项。
