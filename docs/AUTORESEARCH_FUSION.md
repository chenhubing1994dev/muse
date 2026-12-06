# Karpathy Autoresearch 融合到 Muse

更新：2026-12-05

## 上游研究结论

来源：https://github.com/karpathy/autoresearch

Autoresearch 的核心是一个短周期、可比较的自主实验循环：先跑基线，提出一个候选修改，在固定预算下执行，读取固定评估指标，满足目标就保留，否则丢弃，并把每次实验写入结果日志。上游默认将 train.py 作为可修改对象、prepare.py 作为固定评估与数据准备层；示例训练时间预算为五分钟，目标指标为越低越好的 val_bpb。

program.md 还强调固定执行命令、记录内存/状态/说明、失败留痕和复杂度权衡。这些思想适合 Muse 的研究、模型调优、视频参数优化、语音质量优化、性能回归和工具能力改进。

## 不照搬的部分

上游 program.md 的无限循环、直接改动工作树、Git commit/reset 回滚，不适合 Muse 的现有工作区治理。Muse 不复制这些控制方式：

- 不新建 Scheduler、TaskQueue、经验数据库或审批体系。
- 不让实验代理直接覆盖 Muse 工作区或用户文件。
- 不把“模型说更好”当作实验通过；必须有固定评估器、量化指标和运行证据。
- 不由实验比较器批准、合并或发布代码；生产晋级沿用现有人工审批、隔离验证和独立审查。
- 每轮执行必须有明确的运行时长/内存/迭代预算和停止/取消边界，不采用无限执行策略。

## Muse 现有能力映射

| Autoresearch 概念 | Muse 权威组件 |
|---|---|
| Research program / experiment intent | 现有研究课题、TaskQueue Ticket、Commander 计划 |
| Baseline / candidate run | 现有 ExperimentBridge 清单与运行记录 |
| Isolated execution | 现有 TestRunner / EvolutionExecutor / 受控 Worker |
| Fixed metric and result evidence | ExperimentBridge 数值指标、运行状态、原始输出哈希 |
| Keep / discard decision | 新增 AutoresearchEvaluator |
| Durable experiment knowledge | ResearchKnowledgeStore 的 decision 节点与 relates 边 |
| Learning from success/failure | 现有 PhilosophyStore.capture_experience |
| Production improvement gate | 现有 ImprovementStore.validate_and_promote + 独立 ReviewGate + 人工批准 |
| Scheduling / approval | Muse Commander + 原 TaskQueue + human.decision |

## 本次落地

新增 src/muse/autoresearch_adapter.py，提供 AutoresearchEvaluator。它只比较已经通过 ExperimentBridge 保存的基线和候选运行：

1. 要求两个 run ref 都能追溯到已登记的 ExperimentBridge manifest。
2. 校验实验类型、命令、工作目录、超时、内存预算和环境字段完全一致。
3. 要求基线/候选都有 SHA-256 源码指纹，且候选指纹确实不同。
4. 按明确的 minimize / maximize 目标指标比较，要求严格改善并达到可选的绝对改善阈值。
5. 对峰值显存、内存、延迟、失败数等指标执行可选 guardrail；指标缺失时结论为 inconclusive，不能算胜出。
6. 将决策写入 ResearchKnowledgeStore 的稳定 decision 节点，并以 relates 边关联两次运行。
7. 将 keep / discard / inconclusive 分别写入现有 PhilosophyStore 成功、失败或反思经验；使用稳定 source_ref 保证重放幂等。
8. 明确标记结果不是外部事实证据、不是代码批准、也不是生产晋级。

该 Adapter 不运行命令、不创建票据、不调度下一轮、不改写源码，也不调用审批。经 Commander 批准的现有 Worker/隔离执行器负责产生真实 run；后续迭代仍回到 Commander 的唯一队列。生产变更继续走 ImprovementStore 的人工批准与独立 ReviewGate。

## 调用示意

由已授权的业务 Worker 在完成基线与候选实验、并将两者写入 ExperimentBridge 后调用：

~~~python
evaluator = AutoresearchEvaluator(
    experiment_bridge=experiment_bridge,
    philosophy_store=philosophy_store,
)
decision = evaluator.evaluate_candidate(
    baseline_run_ref,
    candidate_run_ref,
    objective_metric="val_bpb",
    direction="minimize",
    minimum_improvement=0.001,
    guardrails={
        "peak_vram_mb": {
            "direction": "minimize",
            "max_relative_regression": 0.05,
        },
    },
)
~~~

decision 为 keep、discard 或 inconclusive。调用方必须检查返回值和关联证据；不得把 keep 解释为批准或部署。

## AMD / Windows 适配边界

上游 README 指向单张 NVIDIA GPU；上游 train.py 直接使用 CUDA 设备能力和 Flash Attention 3 Kernel，pyproject.toml 还显式配置 PyTorch CUDA 12.8 wheel。因此不能把上游训练脚本直接视为 Windows + AMD 环境可运行。本次没有安装依赖、下载模型、启动训练或声称完成 GPU 实测。

Muse 后续应把 ML 训练实现作为独立的领域 Runner 适配器：先验证本机 PyTorch/AMD 后端、Kernel 可用性、显存限制、数据与评估脚本来源，再通过 ExperimentBridge 记录环境和产物。README 列出的 AMD fork 可作为下一轮侦察对象，但必须独立核查其平台支持、许可证、模型/数据来源和评估等价性。

## 已落地的 Commander Worker 闭环（2026-12-06 同步）

- `src/muse/autoresearch_runner.py` 已把 `AutoresearchEvaluator` 接入专用 Commander DAG（`autoresearch.baseline` → `autoresearch.candidate` → `autoresearch.evaluate`），复用唯一 `MuseCommander` 队列与 `human.decision` 审批门（`user:`/`human:` 前缀校验），不另建调度器或队列。
- 已落盘提交后 SHA-256 脚本防篡改校验、OS 沙箱隔离执行（`windows_appcontainer` / `restricted_subprocess` 超时与内存上限）、`KILL_SWITCH` 熔断阻断、guardrail 越界自动 `discard` 且不生成改进提案、仅写入 Agent Track 经验（不碰 User Track），以及 `keep` 后经 `ImprovementStore.validate_and_promote` + 独立 `reviewer_id != implementer_id` 晋级（由 `tests/test_autoresearch_governance.py` 回归锁定）。

## 尚未完成的下一阶段

- 定义可复现的 ML 训练 Runner：数据集/数据切分哈希、随机种子、模型/代码版本、硬件/驱动、精确命令和评估器版本都要进入 manifest。
- 为 AMD 环境选择并验证训练后端；对比实验必须在相同数据、评估器、预算与硬件条件下进行。
- 在现有资源预算下设置有限批次/停止条件；不能继承上游“永不停止”行为。

本次交付覆盖“实验结果比较、Commander 隔离 Worker 闭环与经验回流层”，不宣称 Muse 已具备全自动训练、无限夜间研究或 AMD GPU 成功训练能力。
