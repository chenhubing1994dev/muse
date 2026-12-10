# Muse CLI 完整使用指南与商业变现实战手册

`Muse CLI` 是 Muse（星枢）的命令行版本，将原本分散的 70+ 能力模块统一收口在单一命令 `muse` 下，支持 **Windows 独立绿色版（无需目标机器预装 Python）** 与 **Python Wheel 安装版** 两种形态，适合自动化批处理、定时任务、服务器/工作站无人值守流水线以及高效率创作者工作流。

---

## 一、安装与快速上手

### 方式 A：Windows 独立绿色版（推荐，开箱即用）
构建产物目录：`artifacts/cli-build-20261207/muse-cli-windows-x64/`（同步提供压缩包 `muse-cli-0.1.0-windows-x64.zip`）。

1. 将 `muse-cli-windows-x64` 解压或复制到任意目录（例如 `D:\Tools\muse-cli\`）。
2. 将该目录加入 Windows 用户环境变量 `PATH`（或直接进入该目录运行）：
   ```powershell
   # 临时在当前 PowerShell 会话生效（将路径替换为你的实际解压目录）
   $env:Path = "C:\Tools\muse-cli-windows-x64;$env:Path"

   # 验证安装
   muse --version
   muse --help
   ```
3. **数据隔离提示**：默认读写当前工作目录或系统配置的数据目录；如需与桌面版彻底隔离，只需设置环境变量：
   ```powershell
   $env:MUSE_DATA_DIR = "D:\MuseData\cli-workspace"
   ```

### 方式 B：Python 环境安装（Wheel 包）
如果你已有 Python 3.11+ 环境，可直接安装同目录产出的 `.whl` 包：
```powershell
pip install -e .
muse --version
```

---

## 二、核心命令全景与详细用法

所有命令统一遵循 `muse <子命令> [参数...]`，任意子命令均可加 `--help` 查看完整参数：

```powershell
muse --help                 # 查看分类帮助
muse commands               # 列出全部内建子命令与对应模块
muse <子命令> --help        # 查看具体子命令参数
muse run <模块名> [参数...] # 直接调用 src/muse/<模块>.py 的 main()
```

### 1. 日常与总控（Super Agent 调度与状态）
| 命令 | 功能说明 | 典型用法 |
|---|---|---|
| `muse chat` | 命令行交互对话 | `muse chat --help` |
| `muse task` | `TaskQueue` 任务排队、状态查询与管理 | `muse task --help` |
| `muse memory` | 长期记忆写入、检索与归档 | `muse memory --help` |
| `muse status` | 启动本地 Status / Commander HTTP API 与 Dashboard | `muse status --port 8765` |
| `muse agents` | 查看已注册的 Agent 与能力状态 | `muse agents --help` |
| `muse mind` | 自省与好奇心知识缺口巡检（MindLoop） | `muse mind --help` |
| `muse radar` | 能力雷达与系统短板评估 | `muse radar --help` |
| `muse plan-hour` | 按小时拆解工作负载与日程 | `muse plan-hour --help` |
| `muse progress` | 查看项目进度与里程碑 | `muse progress --help` |

### 2. 视频工厂（端到端出片、质检与交付）
| 命令 | 功能说明 | 典型用法 |
|---|---|---|
| `muse one-click-video` | 一键出片主流程（选题→粤语配音→渲染→硬字幕→QA→MP4/ZIP）与环境自检 | `muse one-click-video produce --topic "主题" --burn-subtitles` |
| `muse canto-video` | 粤语离线 ONNX 配音 + 离线 Whisper ASR 词级硬字幕 + Wan 2.1 多镜头自动时长匹配合流 | `muse canto-video --text-file script.txt --shots-dir shots/ --output-dir out/` |
| `muse video` | 视频工坊主入口（脚本/分镜/合成） | `muse video --help` |
| `muse film` | 电影级多镜头分镜与合成编排 | `muse film --help` |
| `muse video-studio` | 批量视频工作室流水线 | `muse video-studio --help` |
| `muse video-product` | 构建标准化视频交付产品目录与元信息 | `muse video-product --help` |
| `muse video-qa` | 自动音视频质检（FFprobe、黑帧、响度、削波、音画同步） | `muse video-qa --help` |
| `muse video-pack` | 生成多平台发布草稿包（标题/简介/封面/标签，默认 `draft_only`） | `muse video-pack --help` |
| `muse clips` | 长视频/播客高光切片提取 | `muse clips --help` |
| `muse tts` | 本地离线语音合成（Piper TTS） | `muse tts --help` |
| `muse ffmpeg` | FFmpeg 音视频处理技能直调 | `muse ffmpeg --help` |

### 3. 深度研究与知识资产
| 命令 | 功能说明 | 典型用法 |
|---|---|---|
| `muse research` | 主题调研与公开资料采集 | `muse research --help` |
| `muse research-read` | 网页与文献正文抓取提炼 | `muse research-read --help` |
| `muse research-pipeline` | 端到端深度研究流水线（采集→综述→引用） | `muse research-pipeline --help` |
| `muse wiki-audit` | ResearchWiki 证据链与来源新鲜度审计 | `muse wiki-audit --help` |
| `muse wiki-review` | 研究结论独立审查与反证核验 | `muse wiki-review --help` |
| `muse autoresearch` | 自动化假设实验（沙箱评测 `keep` / `discard`） | `muse autoresearch --help` |
| `muse quotes` | 金句与核心观点情报抽取入库 | `muse quotes --help` |
| `muse inspire` | 灵感采集、聚类与选题孵化 | `muse inspire --help` |

### 4. 商业变现、产品构建与账本
| 命令 | 功能说明 | 典型用法 |
|---|---|---|
| `muse business` | 商业机会扫描、痛点评级与变现路径分析 | `muse business --help` |
| `muse value` | 产品定位、卖点提炼与定价策略锻造 | `muse value --help` |
| `muse prototype` | 快速生成可演示业务原型（MVP） | `muse prototype --help` |
| `muse product` | 打包可交付数字产品与说明文档 | `muse product --help` |
| `muse revenue` | 收入账本录入、状态追踪与单位经济效益核算 | `muse revenue --help` |
| `muse portal` | 启动本地展示门户与线索收集入口 | `muse portal --help` |
| `muse prompt` | 高转化提示词模板库管理 | `muse prompt --help` |

### 5. 治理、签名与安全校验
| 命令 | 功能说明 |
|---|---|
| `muse signed-review` | Ed25519 独立签名审查与验签 |
| `muse reviewer-attest` | 审查员身份证明生成与校验 |
| `muse evolution` | 系统演进守卫与变更回滚控制 |

---

## 三、高频实用工作流示例

### 示例 1：一键研究 + 提炼选题 + 写入任务队列
```powershell
# 1. 针对细分赛道运行深度研究
muse research-pipeline --help

# 2. 提取高传播度观点与金句，沉淀到知识库
muse quotes --help

# 3. 将产出拆解为可控任务进入 TaskQueue
muse task --help
```

### 示例 2：视频生产 + 粤语硬字幕合流 + 音视频自动质检 + 交付打包
```powershell
# 1. 一键全流程出片（支持 --burn-subtitles 烧录硬字幕，以及 --wan21-tier S0/S1/S2/S3 直选实机验证档位）
muse one-click-video produce --topic "本地 AI 多智能体架构实战" --shot-source wan21 --wan21-tier S3 --burn-subtitles

# 2. 用已有 Wan 2.1 多镜头 + 粤语脚本一键生成离线配音 + Whisper ASR 词级硬字幕成片
muse canto-video --text-file narration.txt --shots-dir ./wan21_shots --output-dir ./out_subtitled

# 3. 执行技术质量门禁（检查黑帧、冻结帧、EBU R128 响度、削波与音画同步）
muse video-qa --help

# 4. 打包成含 SHA256SUMS 与多平台发布草稿的交付包（人工审核通过后方可交付）
muse video-pack --help
```

### 示例 3：通过 PowerShell 批处理实现夜间无人值守生产
```powershell
$topics = @("AI办公自动化", "跨境电商独立站选品", "个人财务复盘工具")
foreach ($t in $topics) {
    Write-Host ">>> 正在处理选题: $t"
    muse task --help | Out-Null
    # 在此处串联 research / video / video-qa 命令，输出到独立目录并记录日志
}
```

---

## 四、能创造赚钱效应的 5 大实战玩法

Muse CLI 的核心优势在于**本地算力零边际 API 成本 + 标准化质检门禁 + 可脚本化批量复制 + 账本级 ROI 追踪**。以下是 5 种可直接落地的变现玩法：

### 玩法 1：垂直领域矩阵短视频与企业代运营（规模化内容印钞机）
- **赚钱逻辑**：B 站中视频计划、抖音/小红书图文与短视频带货、YouTube Shorts 广告分成，或面向中小 B2B 客户（财税、律所、SaaS、教培、跨境服务商）按月收取 **3,000–15,000 元/月** 的短视频代运营费。
- **Muse CLI 玩法**：
  1. 用 `muse research` + `muse quotes` 每天自动抓取行业热点与权威数据，生成高信息密度口播稿；
  2. 用 `muse tts`（本地零成本配音）+ `muse video` / `muse film` 批量合成横屏（16:9 B 站/YouTube）与竖屏（9:16 抖音/小红书）双版本；
  3. 用 `muse video-qa` 自动拦截黑帧、爆音、静音段与音画不同步，不合格镜头直接单镜头局部返工，避免整片重做；
  4. 用 `muse video-pack` 一键生成各平台标题、简介、标签与封面草稿，人工审核定稿后分发。
- **盈利杠杆**：单人 + 一台本机工作站即可维持 5–10 个垂类账号日更，边际制作成本接近电费。

### 玩法 2：高客单价“带证据链”行业研报与竞品情报订阅
- **赚钱逻辑**：普通 AI 写的文章充满幻觉，客户不愿付费；但**带原始链接、时间新鲜度核验、正反论据对照**的行业情报，在投研、跨境选品、AI 创业圈和企业高管群体中极具付费意愿（知识星球/付费 Newsletter **199–999 元/年**，企业定制竞品月报 **2,000–8,000 元/份**）。
- **Muse CLI 玩法**：
  1. 用 `muse research-pipeline` 定时跑固定竞品清单与关键词；
  2. 用 `muse wiki-audit` 与 `muse wiki-review` 自动标记过期引用、剔除转载重复源并做反证检查；
  3. 用 `muse quotes` 抽取可直接放进 PPT 的数据金句与结论摘要，导出为每周情报专栏或 PDF/HTML 报告交付。
- **盈利杠杆**：同一份高质量底座情报可拆分成“免费公域引流短文 + 付费会员深度周报 + B2B 定制简报”一鱼三吃。

### 玩法 3：长视频 / 播客“高光切片外包工厂”
- **赚钱逻辑**：大量播客主、知识博主、线上课程讲师、企业发布会拥有海量 1–3 小时原片，却没时间剪辑分发。按 **30–100 元/条** 或 **2,000–6,000 元/月（含 30–60 条切片）** 承接切片外包，需求稳定、复购率高。
- **Muse CLI 玩法**：
  1. 用 `muse clips` 自动识别长视频/播客中的高信息密度片段与情绪高点；
  2. 用 `muse ffmpeg` 批量裁切竖屏、压制字幕、统一响度（EBU R128）并叠加 BGM 闪避；
  3. 用 `muse video-qa` 自动出质检报告，用 `muse video-product` 打包成带 `SHA256SUMS.txt` 的客户交付 ZIP，提升专业度与客单价。
- **盈利杠杆**：把传统剪辑师 2 小时的机械切片压缩到 10 分钟人工终审。

### 玩法 4：需求雷达 + 48 小时微产品 / 自动化模板工作室
- **赚钱逻辑**：在细分人群（电商运营、自媒体、程序员、财务、hr）中，卖解决单一痛点的“小而美工具/模板/自动化脚本”（Gumroad、爱发电、小红书店铺、私域交付，单价 **29–299 元**；定制自动化脚本 **1,500–10,000 元/单**）。
- **Muse CLI 玩法**：
  1. 用 `muse business` 扫描细分行业高频痛点与竞品差评，筛选付费意愿强的微需求；
  2. 用 `muse value` 梳理核心卖点、差异化定位与阶梯定价；
  3. 用 `muse prototype` + `muse product` 在 48 小时内产出可运行的本地工具/网页原型与交付文档；
  4. 用 `muse portal` 搭建演示页与线索表单，先收定金/预售再迭代。
- **盈利杠杆**：同一套垂直模板可反复售卖给同行业数百个客户，实现“一次开发、多次复利”。

### 玩法 5：账本驱动的 ROI 复盘与爆款复制飞轮
- **赚钱逻辑**：大多数副业/一人公司赚不到钱，是因为不知道哪个选题、哪个平台、哪类客户真正赚钱。
- **Muse CLI 玩法**：
  1. 把每条视频、每份研报、每个外包项目的制作耗时、线索数与实际回款记录进 `muse revenue`（`RevenueLedger` 严格区分 `estimated` / `confirmed` / `settled` / `refunded`）；
  2. 每周用 `muse autoresearch` 对标题风格、封面结构、脚本钩子做小步对照实验（`keep` / `discard`），保留转化率提升的策略并沉淀进 `muse memory`；
  3. 砍掉低 ROI 渠道，将批处理脚本 80% 的产能倾斜到已验证高转化的细分赛道。

---

## 五、安全与合规边界

1. **本地优先与零密钥泄露**：所有业务数据、SQLite 数据库与媒体产件均保存在本机；同步代码前务必执行 `scripts/pre_github_sync_audit.py`。
2. **人工审批硬门禁**：所有对外商业发布（`video-pack`、`commerce_adapters`）默认处于 `draft_only` 状态，真实发布、收款与外部平台写入必须经由人工审核确认。
3. **质检不过绝不交付**：视频与音频未通过 `video-qa` 技术门禁或未完成人工视觉/听审前，系统默认阻断最终合格包交付，避免劣质内容损害账号权重或客户口碑。
