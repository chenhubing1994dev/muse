# muse-skill-core

Rust 化改造的「Slice 1」：只实现 `docs/ARCHITECTURE.md`「Rust 技能注册中心与项目上下文设计提案」里的**契约层**——`Skill` trait、技能注册中心、项目上下文 SQLite 存储层。本 crate **不**实现任何具体业务技能（研究/文案/分镜/镜头生成/配音/字幕/合成/质检/导出全部仍在 `src/muse/`），也**不**是第二套调度器或第二套记忆库。

## 这是什么

- `skill` 模块：技能作者实现的 `Skill` trait（带 `Input`/`Output` 关联类型，类型安全，不靠字符串拼接传参）；注册中心侧通过自动生成的 `ErasedSkill`（blanket impl）做对象安全的动态分发，调用方不需要关心具体类型。
- `registry` 模块：`SkillRegistry` 内存注册表 + 可选 TOML 策略文件（启停某个技能 / 覆盖其成本类型）。`health_report()` 对每个技能做真实健康探测（调用技能自己的 `health_check()`，不是缓存值），并把"缺失依赖""被策略禁用""探测不可用"三种情况都显式标注 `blocked=true` 和可读 `reason`，不静默降级。
- `project_context` 模块：独立的 SQLite 文件（schema 版本化迁移），承载一个创作项目的 topic/研究笔记/灵感（强制携带"玄学推演／待验证假设"标签，除非显式传入非空覆盖）/角色/分镜/素材/质检报告/反馈，以及产物来源链（`skill_id`/`skill_version`/`input_hash`/上游产物 id，可递归回溯）。

## 这不是什么

- 不是现有 Python `CapabilityRegistry`/`CommanderPlanner`/`resource_governor`/`TaskQueue` 的替代品。是否收编、何时收编，见 `docs/BLOCKERS.md` RB-004、RB-005——本轮默认"先在 Rust 侧独立验证契约可行性，不碰 Python 现有实现"。
- 不是第二个项目数据权威源。这里的 SQLite 文件与 `src/muse/` 现有的若干 SQLite 库（memory/research/task_queue）是**并行存在**的独立文件，不互相同步；合并时机同样见 RB-004。
- 不包含任何具体技能实现（FFmpeg/ComfyUI/TTS 等）。下一步建议的首个真实技能包装见仓库根 `docs/ROADMAP.md` 第 6 节与本轮回复里的"下一步单步动作"。

## 构建与验证

```bash
cargo fmt --check --manifest-path crates/muse-skill-core/Cargo.toml
cargo clippy --all-targets --manifest-path crates/muse-skill-core/Cargo.toml -- -D warnings
cargo test --manifest-path crates/muse-skill-core/Cargo.toml
```

本机无法直接起 shell 的执行环境可以通过 `start_diag_watcher.bat` → `reports/diag_request.flag` 的既有桥接触发：`scripts/diag_auto.py` 已新增对 `scripts/diag_rust_stage.py` 的调用，结果并入 `reports/diag_latest.json` 的 `rust_stage` 字段。`cargo` 不在 PATH 时该阶段诚实报告 `SKIPPED_ENV`（与现有 nvidia-smi 探针同等待遇），不会被静默记为通过。

`rusqlite` 使用 `bundled` feature（从源码编译 SQLite，不依赖系统库），但仍需要一个可用的 C 编译器（Windows 上通常是随 Rust/MSVC 工具链一起安装的 `cl.exe`）——这与本仓库现有 `src-tauri`/`desktop/src-tauri` 已经依赖的本机构建工具链是同一套前提，未引入新的外部依赖类别。
