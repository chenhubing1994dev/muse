# Muse Genesis Evolution X — 权限清单与 L2 实验授权政策草案

- 生成日期：2026-12-10
- 工作区：`D:\AI AGENT\Muse-genesis`（分支 `genesis-x`）
- 说明：按 `MASTER.md` Phase 0 第 6 条要求，一次性汇总本阶段及后续 Phase 1–2 所需权限与授权政策，等待人工审批后执行；未经批准不安装依赖、不修改受保护路径。

---

## 1. 一次性环境与安装权限清单

| 编号 | 级别 | 事项 | 目标位置 / 版本 | 拟执行命令（待批准） | 必要性说明 |
|---|---|---|---|---|---|
| **PERM-01** | L2/L4 | worktree 前端依赖就绪（只读复用或离线 `npm ci`） | `D:\AI AGENT\Muse-genesis\ui-prototype\node_modules`（按 `package-lock.json` 锁定） | `npm --prefix "D:\AI AGENT\Muse-genesis\ui-prototype" ci --offline`（若缓存不足再申请联网 `npm ci`） | 当前全新 worktree 缺失 `ui-prototype/node_modules`，导致 `vite.config.test.js` 与 `svelte-check`（8 处 CSS 模块声明错误）无法在 worktree 跑通。绝不修改主目录 `D:\AI AGENT\Muse\ui-prototype\node_modules`。 |
| **PERM-02** | L4 | Phase 2 上游 `fast-anything` 只读源码审计与本地非全局安装 | `D:\AI AGENT\Muse-genesis\.tools\fast-anything\`（版本待 Phase 2 先审后固定 commit SHA，绝不用 `-g`） | 仅在完成上游仓库（`https://github.com/EL4CTEO/fast-anything`）commit SHA、LICENSE、依赖与安全审查后，再按审查报告给出的精确命令本地安装 | 满足 Phase 2“先审后装、固定版本、本地安装、禁止 `-g`”铁律；本轮尚未下载或安装。 |
| **PERM-03** | L4 | 修改受保护治理文件以接入“规则检查 vs 独立审查”分离与 L2 策略凭证 | 受保护路径：`src/muse/review_gate.py`、`src/muse/task_queue.py`、`src/muse/evolution_executor.py`、`src/muse/improvement.py`（见 `evolution_guard.py:PROTECTED_SURFACES`） | Phase 1 具体改动形成独立 Ticket 与 `diff SHA-256` 后逐项送审，由人工签发审批 | 遵循铁律：受保护路径任何改动均按 L4 单独申请，绝不静默修改或绕过 `PROTECTED_SURFACES`。 |

> **本机已就绪、无需申请安装的工具链**：
> - Python `3.11.9`（`D:\venvs\muse_dev\Scripts\python.exe` 与 `py -3.11`）
> - Rust `rustc 1.100.0` / `cargo 1.100.0`
> - MSVC Build Tools `17.14.37824.6`（`D:\VSBT`，需在编译原生扩展时导入 `VsDevCmd.bat` / `vcvars64.bat`）
> - Node `v24.20.0` / `npm 11.19.0` / `npx 11.19.0`
> - Git `2.56.0.windows.4` / FFmpeg `8.1.1`
> - 硬件（`resource_governor` 实测）：12 逻辑核 CPU、39.65 GiB RAM（可用 21.94 GiB）、AMD Radeon RX 6750 GRE 12GB（DXGI 可用 11.21 GiB）

---

## 2. L2 隔离实验授权政策草案（`POLICY-GX-L2-V1`）

为避免 Phase 1–2 每个隔离实验都停下等待单次审批，申请批准以下有界 L2 实验授权政策：

- **允许范围（Scope）**：
  - 仅限 worktree `D:\AI AGENT\Muse-genesis`（分支 `genesis-x`）及其临时目录 / `artifacts/genesis_x/`。
  - 仅允许执行隔离单元测试、回归测试、性能 profiling、无副作用负载基准脚本与 `ExperimentBridge` 记录。
  - **严格禁止**：触碰主目录 `D:\AI AGENT\Muse`、生产 `data/`、`ui-prototype/dist`、任何 `PROTECTED_SURFACES` 路径、系统环境变量/凭证、常驻服务（ComfyUI/LM Studio/PSMUX）、网络外传、付费 API 或正式升级（L3 仍须逐项审批凭证）。
- **资源预算（Budget）**：
  - 并发上限：遵循 `resource_governor.ResourcePolicy`（默认保留 1 CPU 核、2 GiB RAM，L2 实验单次并发不超过 4 workers；GPU 仅只读探测，不抢占本地模型服务）。
  - 单次实验超时：`<= 300s`；单次沙箱内存上限：`<= 2 GiB`（全量回归测试单独按 `<= 900s` / `4 GiB`）。
  - 成本上限：`US$0.00`（纯本地执行，禁止付费云端 API）。
- **有效期与撤销（TTL & Revocation）**：
  - 建议有效期：7 天（`2026-12-10` 至 `2026-12-17`），可随时通过 `KILL_SWITCH` 或撤销记录立即中止。
- **现有审批体系缺口与对应 Ticket（不绕过）**：
  - 经核查 `src/muse/task_queue.py`（L402–L589），现有 `approval_credentials` 仅支持单次 `single_task_dispatch`（`ttl_seconds` 上限 900 秒，单 `ticket_id` 一次性消费），**尚未原生支持时间/预算/范围受限的 L2 策略凭证**。
  - **处理方式**：按 `MASTER.md` 铁律不绕过现有体系——已规划 **Ticket `GX-P1-01`**（L4 受保护路径申请），待人工批准后在 `TaskQueue` 现有 `approval_credentials` 机制上扩展只读可撤销的 L2 Policy Grant（或在此之前，每个需要写操作的 Ticket 继续逐项走人工审批）。
