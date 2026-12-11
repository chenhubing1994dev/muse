# Muse Genesis Evolution X — `fast-anything` 上游审计报告（Phase 2 · GX-P2-01）

- 审计日期：2026-12-10
- 审计方式：纯只读源码与元数据核查（未安装、未运行任何上游二进制或脚本）
- 上游仓库：`https://github.com/EL4CTEO/fast-anything`
- 固定版本 / Commit SHA：**`v1.8.2`** / **`27cb75353acedd90265336cb78297d2052f60275`**（提交时间 `2026-12-09T23:38:25Z`，175 个文件）
- 许可证：**`MIT OR Apache-2.0`**（`Cargo.toml`、`LICENSE-MIT`、`LICENSE-APACHE`、`npm/fast-anything/package.json` 一致；均属宽松许可，与 Muse 完全兼容）

## 1. 架构、依赖与关键机制核查

| 核查维度 | 实测结论（固定于 `27cb7535`） |
|---|---|
| **核心依赖 (`Cargo.toml`)** | `edition = "2024"`、`rust-version = "1.88"`（本机 `rustc 1.100.0` 满足）。直接依赖仅 8 个 crate：`anyhow 1.0.105`、`clap 4.6.10`、`fs2 0.4.3`、`libloading 0.9.1`、`serde 1.0.229`、`serde_json 1.0.154`、`tree-sitter 0.26.9`、`tree-sitter-swift 0.7.4`（Unix 另含 `libc`）。**CLI 本体无网络/HTTP/遥测依赖**。 |
| **Python / PyO3 (`src/python.rs`)** | 生成 `pyo3`（`extension-module`, `abi3-py310`）单函数 Rust crate；在 Windows 上自动传 `-X utf8` 并处理 `py` 启动器参数；通过标记块回写模块并支持 `FAST_ANYTHING_DISABLE=1` 走原实现。 |
| **JS/TS / napi-rs (`src/node.rs`)** | 生成 `napi` v3 / `napi-derive` v3 / `napi-build` v2 crate（带 `catch_unwind`）；启用后通过 `if (!process.env.FAST_ANYTHING_DISABLE)` 切换，禁用时可逐字节移除标记块。 |
| **多语言 FFI 与 MCP (`src/mcp.rs`)** | Python/JS 外语言通过单 C ABI 入口 + `libloading` 调用。内置 MCP Server 暴露 **12 个工具**：`fast_scan`、`fast_port`、`fast_verify`、`fast_enable`、`fast_disable`、`fast_bench`、`fast_cuda_device`、`fast_cuda_trace`、`fast_report`、`fast_status`、`fast_languages`、`fast_doctor`。 |
| **状态、缓存与回滚 (`src/state.rs`)** | 状态存 `<project>/.fast/state.json`，自带 `.fast/.gitignore`（提交 `ports/*/src` 与 `Cargo.toml`，忽略 `target/`、`*.jsonl`、`backup/`、`profile.*`、`verify.json`）。`enable` 仅插入带 `>>> fast-anything: <id> >>>` / `<<< fast-anything: <id> <<<` 标记块，`disable` 逐字节移除；`FAST_ANYTHING_DISABLE=1` 可即时回退原实现。 |
| **npm 分发 (`npm/fast-anything/`)** | 包名 `@el4cteo/fast-anything@1.8.2`（`node >=18`），含预编译 `optionalDependencies`：`@el4cteo/fast-anything-win32-x64@1.8.2` 等 5 平台包。 |
| **skills / commands / docs / tests** | `skills/fast-anything/SKILL.md`、`commands/fast.md`、`docs/LANGUAGES.md`、`tests/plugin_manifests.rs`、`examples/`（含 Python/Node/C++/Go/Java/CUDA 示例）。 |

## 2. Windows 兼容性评估
- **CLI 与运行时**：原生支持 Windows x64（`@el4cteo/fast-anything-win32-x64` 或本机 `cargo install --git ... --rev 27cb7535... --root .tools/fast-anything`），已针对 Windows UTF-8 管道、PowerShell 与 `py` 启动器做适配。
- **关键编译前置条件**：编译生成的 PyO3 / napi-rs Rust 产物需要 MSVC 链接器（`cl.exe` / `link.exe`）。本机已安装 `D:\VSBT`（`17.14.37824.6`），但默认 `PATH` 中 `cl = null`，因此调用 `verify` / `cargo build` 前必须加载 `VsDevCmd.bat` / `vcvars64.bat` 环境。

## 3. 安全风险与 Muse 治理约束
1. **禁止 `go` 与 `--agent`（高风险）**：`src/agent.rs` 会直接通过 `Command::new` 拉起 `claude` 或 `codex exec --sandbox workspace-write -`，绕过 `MuseCommander` / `TaskQueue` / `ReviewGate` 并可能产生付费云端调用。Muse Adapter 必须在入口硬拒绝 `go` 与 `--agent`，Rust 候选代码只由 Muse Builder 按 `TASK.md` 编写。
2. **`.fast/` 录制文件按敏感数据隔离**：`port` 录制的真实调用（`*.jsonl`）禁止入库、禁止外传、禁止手工修改；`scan`/`port`/`bench` 必须使用无副作用、全脱敏的合成负载脚本。
3. **`enable` 属 L3 源码改动**：会向目标模块追加标记块，必须经过 `enforce_protected_surfaces` 检查（严禁作用于任何 `PROTECTED_SURFACES`）并持有有效人类审批凭证；启用后必须实测编译产物缺失及 `FAST_ANYTHING_DISABLE=1` 时可安全回退。
4. **供应链防护**：官方域名仅为 `fastanything.com`，上游 README 明确警示带连字符的 `fast-anything[.]com` 为仿冒站，严禁访问或下载。安装必须固定 commit SHA `27cb75353acedd90265336cb78297d2052f60275`（`v1.8.2`）并限定本地目录 `<workspace>/Muse-genesis/.tools/fast-anything/`（禁止 `-g`）。

## 4. 与 Muse 兼容性及能力分流结论
- **不搬运上游源码**：以固定版本本地安装 + 薄 Adapter（`src/muse/fast_anything_adapter.py`）接入，并登记到现有 `CapabilityRegistry`（`capability_id = "perf.fast_anything"`）。
- **可复用范围**：仅限 Muse 内 Python / JS / TS 的顶层、确定性、纯数据 CPU 密集函数（例如字幕排版与音频能量窗口/镜头切分计算等）；禁止移植涉及 I/O、数据库、子进程、FFmpeg 管道、模型推理或凭证/审批/权限的函数。
- **非纯 CPU 热点分流**：FFmpeg 链、SQLite、文件与多模态预处理先做 `cProfile` / 计时剖析，用参数、索引、缓存、并发或算法优化，不为 Rust 化而 Rust 化。

## 5. 待批准本地安装命令（`PERM-02`）
任选其一（均限定在 worktree 本地目录，不使用 `-g`）：
- 方式 A（Rust 源码固定 SHA 本地编译安装，推荐，零 npm 二进制信任面）：
  `cargo install --git https://github.com/EL4CTEO/fast-anything --rev 27cb75353acedd90265336cb78297d2052f60275 --locked --root "<workspace>/Muse-genesis/.tools/fast-anything"`
- 方式 B（npm 本地锁定版本安装）：
  `npm --prefix "<workspace>/Muse-genesis/.tools/fast-anything" install --no-save @el4cteo/fast-anything@1.8.2`
