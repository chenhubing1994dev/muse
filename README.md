# 璇玑 (Xuanji) — Grace 0.3.8 × 神血 (Ichor 0.4.0) 双引擎超融合 · 本地优先自主智能体与东方美学工坊

<p align="center">
  <img src="docs/assets/muse-cover.png" alt="璇玑封面" width="100%" />
</p>

<p align="center">
  <img src="docs/assets/muse-icon.png" alt="璇玑图标" width="72" />
</p>

> **让灵感成为问题，让研究沉淀为知识，让知识推动创造与进化。**
>
> **157 个零依赖多语言原生与 Wasm32 模块 · 五十玄枢大满贯（79 Grace + 78 神血 · 50 个 Grace ELF + 74 台神血 Wasm32） · 103 台 Wasm32 微引擎合计仅 201.8 KB · 50 个 Zero-LLVM 原生 ELF 合计仅 1,352.4 KB · 0% LLVM / 0% Clang / 0% GC。**

![Local-First](https://img.shields.io/badge/Mode-Local--First-0f766e)
![Grace 0.3.8](https://img.shields.io/badge/Grace%200.3.8-50%20Native%20ELFs%20%2B%2029%20Wasm32-3f6659)
![Ichor 0.4.0](https://img.shields.io/badge/Ichor%200.4.0-4%20Native%20ELFs%20%2B%2074%20Wasm32-b64234)
![Polyglot Stack](https://img.shields.io/badge/Hyper--Fusion-157%20Production%20Modules-c9a96a)
![Release](https://img.shields.io/badge/Arch%20CachyOS-xuanji--desktop%200.1.0--143-16a34a)
![Zero Dependencies](https://img.shields.io/badge/Wasm32%20Total-201.8%20KB%20(103%20Engines)-0284c7)
![Fascon Native Core](https://img.shields.io/badge/Fascon%20v1.0.0-ABI%20v10007%20%C2%B7%2028%20Pillars-ea580c)
![Post-Quantum](https://img.shields.io/badge/PQC-ML--DSA--65%20%2B%20SHA3--256-7c3aed)

**最新状态快照（2026-12-31 · `xuanji-desktop 0.1.0-143` · 157 模块《五十玄枢大满贯》· 50 个 Grace 原生 ELF：79 Grace + 78 神血）**：璇玑正式达成 **50 个 Zero-LLVM Grace 原生 ELF（157 生产模块）里程碑**，一举新增 **Grace 知识藏经阁引擎**（第 48 号 ELF，`24,584 B`，`0 ms`，直连 `KnowledgeView` 离线/在线沉淀洞察、提炼精华与图谱串联）、**Grace 记忆守夜人引擎**（第 49 号 ELF，`24,584 B`，`0 ms`，直连 `MemoryView` 执行双轨隐私边界审计、长期铭刻与脉络召回）与 **Grace 进化脉冲引擎**（第 50 号里程碑 ELF，`24,584 B`，`0 ms`，直连 `EvolutionView` 驱动提案生成、基准压测、人工批准合入与基因变异）；全仓 **50 个原生 ELF 合计 `1,384,848 B`（`1,352.4 KB`）**，**103 台 Wasm32 合计 `206,600 B`（`201.8 KB`）**。

---

## 🔥 为什么是「神血 × Grace 超融合」：震撼级硬核提升

在 **2026-12-30** 的全栈重构中，璇玑把自研 **Zero-LLVM、零 GC、静态代数效应与 DBM 契约验证** 的双先锋语言——**Grace 0.3.8**（负责极小原生 ELF、硬件 SIMD 密码学/哈希与定点东方画卷）与 **神血 Ichor 0.4.0**（负责零拷贝线性内存浮雕渲染、实时物理/天文/声律 DSP 与抗锯齿交互）——深度熔铸进同一套桌面端与 WebKitGTK 工坊：

| 核心对比维度 | 优化前（纯 JS / 单引擎 Ichor 原生） | Grace 0.3.8 × Ichor 0.4.0 超融合后 | 实测提升幅度 |
| :--- | :--- | :--- | :--- |
| **原生 CLI 二进制体积** | 4 个 Ichor ELF 合计 `1,054,048 B`（单文件 `263,512 B` / 257 KB） | 31 个 Grace ELF 合计 **`889,080 B`**（单文件 **`24,584 B`–`45,064 B`**） | **单模块体积直降 82.9%–90.7%（瘦身 5.8×–10.7×）** |
| **原生引擎运行延迟** | Node/Python 扫描与哈希通常数十毫秒 | `xuanji-grace-pulse` / `ledger` / `audit` / `summary` **`0 ms`**、`vault` / `rank` **`1 ms`**、`manifest` **`3 ms`** | **毫秒级甚至亚毫秒级瞬时响应** |
| **硬件加速密码学与哈希** | 软件实现或外部进程调用 | 原生直调 **SHA-NI 硬件 SHA-256** + **SSE4.2 CRC-32C** + **>20 GB/s WyHash** + **Base64URL** | **零外部依赖、密码级防篡改与去重** |
| **权限安全隔离** | 传统脚本默认拥有全盘读写权限 | 编译期 **代数效应能力防火墙**（`with fs.Read` 只读探针零写入，审计/账本/画廊按需授予 `fs.Write`） | **最小权限物理级锁死** |
| **前端 Wasm32 引擎总载荷** | 传统大型图形/音频库动辄数 MB | **75 台 Wasm32 微引擎合计仅 `152,128 B`（`148.6 KB`）**（最小帧控器 **`129 B`**） | **体积缩小百倍级，免下载瞬时装载** |
| **Linux WebKitGTK 流畅度** | 切换页签一次性启动全部引擎 + 残留模糊滤镜造成掉帧 | **`runProgressiveAtelierHydration()` 24 ms 错峰渐进水合** + `html.xj-sw-webkit` 全局禁用 `backdrop-filter` + `!document.hidden` 后台休眠 + `xuanji_frame_governor.wasm` 滚动让帧 | **软件渲染下丝滑无尖峰、后台零空转** |
| **编译构建速度** | 传统 LLVM / Rust 全量构建以秒/分钟计 | Grace Wasm32 **`0.8 ms–7.1 ms`**、Grace 原生 ELF **`33.4 ms–56.3 ms`** | **瞬时编译迭代，Zero-LLVM 无重型依赖** |

---

## ⚔️ 璇玑 110 大超融合模块全景图 · 越王神剑（55 Grace + 55 神血 · 31 ELF + 75 Wasm32）

### 一、31 大 Grace 0.3.8 Zero-LLVM 原生 x86-64 引擎（合计 `889,080 B` / `868.2 KB`）

全部由 Grace 0.3.8 静态编译为独立原生 ELF，零 Python/Node/LLVM/libc 额外运行时包袱，安装至 `/usr/bin/xuanji-grace-*`：

| 引擎二进制 | 体积 | 能力防火墙 | 实测耗时 | 核心战力 |
| :--- | :--- | :--- | :--- | :--- |
| `xuanji-grace-pulse` | `28,680 B` | `with fs.Read` | `0 ms` | 本机算力心率与内存/负载/运行时长原生脉象探测器 |
| `xuanji-grace-vault` | `36,872 B` | `with fs.Read` | `1 ms` | 硬件 **SHA-NI** SHA-256 作品匣完整性校验与 Merkle 根指纹（`run_grace_vault_hash`） |
| `xuanji-grace-ledger` | `28,680 B` | `with fs.Read + fs.Write` | `0 ms` | 作品匣墨迹账本极速扫描与 Markdown 清单导出 |
| `xuanji-grace-gallery` | `28,680 B` | `with fs.Read + fs.Write` | `33.4 ms` 编译 | 宋韵离线 HTML 画廊生成器（零外部依赖、双击即览） |
| `xuanji-grace-audit` | `45,064 B` | `with fs.Read + fs.Write` | `0 ms` | **SHA-NI + SSE4.2 CRC-32C** 优先接管审计/检索/安全去重（默认 / `--search` / `--dedup`） |
| `xuanji-grace-index` | `36,872 B` | `with fs.Read` | `0–1 ms` | **>20 GB/s WyHash** 全工作区分类画像与 `--query` 片段瞬时检索（`run_grace_workspace_index`） |
| `xuanji-grace-manifest` | `45,064 B` | `with fs.Read` | `3 ms` | **SHA-NI + CRC-32C + WyHash + Base64URL** 密码学资产清单与可复制证明（`run_grace_asset_manifest`） |
| `xuanji-grace-rank` | `28,680 B` | `with fs.Read` | `1 ms` | 多维 Top-12 作品榜书排序器（`size` / `mtime` / `name`，`run_grace_rank_works`） |
| `xuanji-grace-summary` | `28,680 B` | `with fs.Read` | `0 ms` | 作品匣五类资产（画作 / 古乐音频 / 影像视频 / 文稿数据 / 其他）分布画像（`run_grace_workspace_summary`） |
| `xuanji-grace-health` | `24,584 B` | `with fs.Read` | `0 ms` | 作品匣健康体检引擎（空文件 / 超大文件 / 最大件 / 健康分，`run_grace_workspace_health`） |
| `xuanji-grace-ext` | `28,680 B` | `with fs.Read` | `1 ms` | 作品匣扩展名精细画像引擎（PNG / JPG / WAV / MP4 / HTML / Wasm 主力格式占比，`run_grace_ext_profile`） |
| `xuanji-grace-timeline` | `28,680 B` | `with fs.Read` | `0 ms` | 作品匣六段编年演进轴引擎（今日 / 3日 / 7日 / 14日 / 30日 / 更早 + 峰值时段，`run_grace_timeline`） |
| `xuanji-grace-buckets` | `24,584 B` | `with fs.Read` | `0 ms` | **极小 24 KB** 作品匣五档体积量级与均重分布引擎（微/小/中/大/巨件，`run_grace_size_buckets`） |
| `xuanji-grace-dups` | `24,584 B` | `with fs.Read` | `0 ms` | **极小 24 KB** 作品匣同字节量级疑似重件排查与可省空间估算引擎（`run_grace_dup_scan`） |
| `xuanji-grace-depth` | `24,584 B` | `with fs.Read` | `1 ms` | **极小 24 KB** 作品匣目录树深度、根/子层件数与最深路径拓扑测绘引擎（`run_grace_dir_topology`） |
| `xuanji-grace-stale` | `24,584 B` | `with fs.Read` | `1 ms` | **极小 24 KB** 作品匣零字节空档、微档与超 1 MiB 大档净度巡检引擎（`run_grace_stale_audit`） |
| `xuanji-grace-namelen` | `24,584 B` | `with fs.Read` | `1 ms` | **极小 24 KB** 作品匣文件名空格、UTF-8 编码与超长路径规范体检引擎（`run_grace_name_hygiene`） |
| `xuanji-grace-magic` | `28,680 B` | `with fs.Read` | `2 ms` | 作品匣二进制魔数头字节真身校验引擎（PNG/JPG/WebP/WAV/Wasm/ELF/PDF，`run_grace_magic_audit`） |
| `xuanji-grace-quota` | `28,680 B` | `with fs.Read` | `2 ms` | **20 台 Grace ELF 里程碑** — 作品匣仓容算筹与压缩省空预测引擎（`run_grace_quota_forecast`） |
| `xuanji-grace-entropy` | `28,680 B` | `with fs.Read` | `2 ms` | **90 模块里程碑** — 作品匣字节熵态与密实度感知引擎（高密/文稿/低熵/空档，`run_grace_entropy_scan`） |
| `xuanji-grace-prefix` | `28,680 B` | `with fs.Read` | `1 ms` | 作品匣命名谱系与前缀归族画像引擎（神血/Grace/五音/文稿/杂项，`run_grace_prefix_family`） |
| `xuanji-grace-balance` | `24,584 B` | `with fs.Read` | `0 ms` | **极小 24 KB** 作品匣体量均衡度、重心占比与资产配比衡算引擎（`run_grace_balance_audit`） |
| `xuanji-grace-checksum` | `28,680 B` | `with fs.Read` | `1 ms` | **24 台 Grace ELF 满贯** — 作品匣 FNV-1a 64-bit 瞬时卷宗指纹与稳态漂移核验引擎（`run_grace_vault_checksum`） |
| `xuanji-grace-media` | `28,680 B` | `with fs.Read` | `1 ms` | **25 台 Grace ELF 里程碑** — 作品匣四维媒介（画卷/声律/微擎/文稿）产能雷达引擎（`run_grace_media_radar`） |
| `xuanji-grace-centennial` | `24,584 B` | `with fs.Read` | `2 ms` | **第 99 模块 · 百器总检** — 极小 24 KB 作品匣全栈甲等健康总评与格式拓扑总检引擎（`run_grace_centennial_audit`） |
| `xuanji-grace-hotspots` | `28,680 B` | `with fs.Read` | `1 ms` | **第 101 模块 · 热点雷达** — 目录热点与重仓子匣占比探测、集中度评级引擎（`run_grace_hotspots`） |
| `xuanji-grace-sparsity` | `24,584 B` | `with fs.Read` | `1 ms` | **第 103 模块 · 碎片巡检** — 极小 24 KB 碎档密度、空匣扫描与目录规整度巡检引擎（`run_grace_sparsity`） |
| `xuanji-grace-archive-risk` | `24,584 B` | `with fs.Read` | `1 ms` | **第 105 模块 · 合规护盾** — 极小 24 KB 零压缩包、零临时杂项与超大档隐患核验引擎（`run_grace_archive_risk`） |
| `xuanji-grace-ledger-seal` | `28,680 B` | `with fs.Read` | `1 ms` | **第 107 模块 · 第 30 号 ELF 百八封签** — 确定性 FNV-1a 目录树指纹封签与媒/码/文三类总账引擎（`run_grace_ledger_seal`） |
| `xuanji-grace-tiers` | `24,584 B` | `with fs.Read` | `1 ms` | **第 109 模块 · 阶梯带宽** — 极小 24 KB 体积四级分层与局域网同步耗时预估引擎（`run_grace_tiers`） |
| `xuanji-grace-recent` | `24,584 B` | `with fs.Read` | `0 ms` | **极小 24 KB** 作品匣近期活跃窗口统计（24h / 7d / 30d + 最新作品，`run_grace_recent_activity`） |

### 二、24 台 Grace 0.3.8 Wasm32 东方美学微引擎（合计 `47,125 B` / `46.0 KB`）

100% 纯定点整数运算、零浮点误差、零 `requestAnimationFrame` 常驻消耗，集齐**宋代四君子（梅 · 兰 · 竹 · 菊）**与**岁寒三友（松 · 竹 · 梅）**：

| 模块 | 体积 | 亮点与东方意象 |
| :--- | :--- | :--- |
| `xuanji_grace_fractal.wasm` | `859 B` | Q12 定点朱利亚分形直绘 |
| `xuanji_grace_taiji.wasm` | `2,130 B` | Q10 定点太极两仪 + 先天八卦铜镜徽章 |
| `xuanji_grace_wave.wasm` | `1,382 B` | 宋代海水江崖纹叠浪织锦 |
| `xuanji_grace_lattice.wasm` | `1,263 B` | 宋代冰裂纹 Voronoi 窗棂格栅 |
| `xuanji_grace_cloud.wasm` | `1,384 B` | 宋代流卷如意祥云纹 |
| `xuanji_grace_bamboo.wasm` | `1,613 B` | **四君子·竹 / 岁寒三友·竹** — 宋韵墨竹清影与朱印 |
| `xuanji_grace_plum.wasm` | `2,143 B` | **四君子·梅 / 岁寒三友·梅** — 暗香疏影老干五瓣寒梅（4 套设色 + 4 档花讯） |
| `xuanji_grace_orchid.wasm` | `1,806 B` | **四君子·兰** — 幽谷素兰弧叶与三瓣兰花（4 套设色 + 4 档兰韵） |
| `xuanji_grace_chrysanthemum.wasm` | `1,579 B` | **四君子·菊** — 东篱寒菊多层辐射花瓣（4 套设色 + 4 档菊姿） |
| `xuanji_grace_lotus.wasm` | `2,514 B` | **宋韵清供·莲** — 双层莲瓣、缺口莲叶叶脉与同心水波（81 色，4 套设色 + 4 档莲波） |
| `xuanji_grace_pine.wasm` | `1,963 B` | **岁寒三友·松** — 苍翠老松、扇形针簇与远山淡雾（71 色，4 套设色 + 4 档松风） |
| `xuanji_grace_crane.wasm` | `2,335 B` | **松鹤延年·鹤** — 丹顶仙鹤、S 型鹤颈、朱砂红日与池水倒影（69 色，4 套设色 + 4 档鹤姿） |
| `xuanji_grace_pagoda.wasm` | `1,933 B` | **宋代铁塔·宝塔** — 五层飞檐塔身、金顶刹尖、灯火拱门与弦月（68 色，4 套设色 + 4 档塔景） |
| `xuanji_grace_screen.wasm` | `2,694 B` | **宋代四折·屏风** — 漆框铜铰、远山烟雨与孤舟横渡（93 色，4 套设色 + 4 档屏景） |
| `xuanji_grace_fan.wasm` | `2,167 B` | **清风竹骨·折扇** — 洒金扇面、铜钉扇骨与远山落墨（75 色，4 套设色 + 4 档扇景） |
| `xuanji_grace_pendant.wasm` | `1,659 B` | **平安云雷·玉佩** — 如意结编绳、金珠流苏与云雷雕纹（83 色，4 套玉质 + 4 档雕纹） |
| `xuanji_grace_bridge.wasm` | `2,024 B` | **汴河宋韵·虹桥** — 单孔木构拱桥、朱栏垂柳与河波倒影（105 色，4 套设色 + 4 档桥景） |
| `xuanji_grace_xuanpaper.wasm` | `2,323 B` | **澄心堂泥金宣纸** — 乌丝/朱丝界格、鱼尾暗花与压纸铜镇尺（83 色，**文房四宝·纸**） |
| `xuanji_grace_sundial.wasm` | `2,123 B` | **汉唐赤道铜日晷** — 256×160 十二时辰赤道晷盘、晷针投影与四时日影（**`8.49 ms` / `285` 色**，**古天仪·日晷**） |
| `xuanji_grace_teapot.wasm` | `2,065 B` | **宜兴西施紫砂壶** — 256×160 紫砂砂粒、弯流壶把与袅袅茶烟（**`8.57 ms` / `294` 色**，**20 台 Grace Wasm 里程碑**） |
| `xuanji_grace_scroll.wasm` | `2,177 B` | **宋韵青绿山水手卷** — 256×160 玉轴锦裱、青绿叠嶂与云岚江影（**`8.70 ms` / `275` 色**，4 套设色） |
| `xuanji_grace_koi.wasm` | `2,219 B` | **宋韵荷塘双鲤图** — 256×160 荷叶清波、丹顶双鲤与同心涟漪（**`7.79 ms` / `224` 色**，4 套池韵） |
| `xuanji_grace_lantern.wasm` | `2,369 B` | **宋韵上元六角花灯** — 256×160 木格纱灯、暖烛流晕与朱红流苏（**`8.65 ms` / `760` 色**，4 套灯韵） |
| `xuanji_grace_pavilion.wasm` | `2,401 B` | **宋韵湖心亭** — 256×160 重檐攒尖顶、远山烟岚与湖水倒影（**`8.35 ms` / `297` 色**，**24 台 Grace Wasm32 圆满**） |

### 三、51 台神血 (Ichor 0.4.0) Wasm32 物理、声律与浮雕微引擎（合计 `105,003 B` / `102.5 KB`）

全部受 Octagon DBM 静态契约保护（零除零 / 零越界）、零 GC、在线性内存中直出像素或无损 PCM 音频：

| 模块 | 体积 | 核心绝技 |
| :--- | :--- | :--- |
| `xuanji_bell_chime.wasm` | `1,886 B` | **曾侯乙青铜编钟** — 256×192 定向光浮雕甬钟、乳钉枚与雷纹鼓部（**`3.92 ms` / `1,403` 色**，4 套包浆） |
| `xuanji_guqin.wasm` | `2,290 B` | **仲尼式七弦古琴** — 256×192 蛇腹断纹漆面、7 根丝弦与 13 金徽（**`3.84 ms` / `94` 色**，4 套大漆） |
| `xuanji_pipa.wasm` | `2,036 B` | **紫檀曲项琵琶** — 256×192 梨形共鸣箱、品位竹桁与 4 根丝弦（**`3.49 ms` / `107` 色**，**古乐三绝齐聚**） |
| `xuanji_blue_white.wasm` | `2,296 B` | **缠枝莲青花梅瓶** — 256×192 高肩御窑瓷器、如意云肩与仰莲瓣纹（**`2.96 ms` / `190` 色**，4 套釉色） |
| `xuanji_censer.wasm` | `2,493 B` | **博山宣德铜炉** — 256×192 三足桥耳金雪斑古铜炉与篆香青烟（**`2.89 ms` / `191` 色**，4 套包浆） |
| `xuanji_teabowl.wasm` | `1,630 B` | **建窑兔毫茶盏** — 256×192 辐射兔毫/曜变天目釉与点茶沫饽（**`1.34 ms` / `426` 色**，4 套窑釉） |
| `xuanji_lantern.wasm` | `1,950 B` | **宋代六角宫灯** — 256×192 暖光烛晕、描金飞檐灯顶与流苏（**`2.13 ms` / `703` 色**，百版庆典） |
| `xuanji_inkstone.wasm` | `2,107 B` | **宋代石渠端溪砚** — 256×192 砚池墨液高光、鸲鹆石眼与描金徽墨锭（**`2.37 ms` / `133` 色**，4 套名砚） |
| `xuanji_brush.wasm` | `1,944 B` | **湘妃紫竹湖笔** — 256×192 铜箍斗笔、狼毫锋颖与宣纸墨韵晕染（**`2.59 ms` / `713` 色**，**文房四宝·笔**） |
| `xuanji_inkstick.wasm` | `2,740 B` | **描金松烟御墨** — 256×192 云龙团花浮雕、朱砂款识与宋锦底衬（**`3.13 ms` / `99` 色**，**文房四宝齐聚**） |
| `xuanji_compass.wasm` | `2,096 B` | **汉代青铜司南** — 256×192 天圆地方栻盘与磁勺（**`2.13 ms` / `121` 色**，4 套古盘样式，**60 模块一甲子镇馆之作**） |
| `xuanji_armillary.wasm` | `2,071 B` | **璇玑玉衡浑天仪** — 256×192 黄赤经纬铜环、中央玉球与星宿夜幕（**`2.52 ms` / `549` 色**，**华夏古天仪三绝合璧**） |
| `xuanji_bagua.wasm` | `2,020 B` | **宋韵太极八卦玉盘** — 256×192 八角玉盘、八宫爻纹与阴阳太极（**`3.08 ms` / `184` 色**，**64 模块六十四卦镇馆之作**） |
| `xuanji_chime_jade.wasm` | `2,174 B` | **商周玉磬雅乐器** — 256×192 朱漆鎏金磬架、流苏与青白翡翠玉磬（**`2.41 ms` / `182` 色**，**古乐四绝合璧**） |
| `xuanji_ruyi.wasm` | `1,802 B` | **玉雕灵芝如意** — 256×192 灵芝云头、S 曲玉柄与金穗流苏（**`1.99 ms` / `164` 色**，**50 台 Wasm32 里程碑镇馆之作**） |
| `xuanji_ding.wasm` | `2,318 B` | **商周青铜礼鼎** — 256×192 立耳三足、饕餮云雷纹与礼香袅袅（**`2.19 ms` / `598` 色**，**70 模块 & 30 台神血 Wasm32 镇馆之作**） |
| `xuanji_phoenix.wasm` | `1,973 B` | **商周玉凤佩饰** — 256×192 蜷尾凤冠、臣字目与金珠丝绦（**`1.80 ms` / `222` 色**，**72 模块七十二候镇馆之作**） |
| `xuanji_dragon_seal.wasm` | `2,414 B` | **传国蟠龙玉玺** — 256×192 蟠龙印纽、方台玉玺与朱砂篆印（**`2.02 ms` / `192` 色**，**32 台神血 Wasm32**） |
| `xuanji_bi_disc.wasm` | `1,960 B` | **汉代礼天谷纹苍璧** — 256×192 谷纹乳丁、云卷内环与朱绳金珠（**`2.38 ms` / `594` 色**，4 套古玉） |
| `xuanji_konghou.wasm` | `2,357 B` | **唐韵凤首箜篌** — 256×192 敦煌弯弓音箱、鎏金凤首与十一金弦（**`2.37 ms` / `177` 色**，古乐五绝） |
| `xuanji_xiao_flute.wasm` | `2,202 B` | **湘妃紫竹洞箫** — 256×192 湘妃斑竹竹节、六按音孔与朱红流苏（**`2.25 ms` / `437` 色**，古乐六绝） |
| `xuanji_guzheng.wasm` | `2,114 B` | **宋韵雁柱古筝** — 256×192 桐木拱面、S 形雁柱与绿弦金丝（**`2.06 ms` / `164` 色**，古乐七绝 · 80 模块满贯） |
| `xuanji_xun_ocarina.wasm` | `2,514 B` | **商周雅乐陶埙** — 256×192 卵形陶体、云雷肩纹与六按音孔（**`2.72 ms` / `257` 色**，古乐八音 · 60 台 Wasm32） |
| `xuanji_drum_jiangu.wasm` | `2,274 B` | **战国楚漆建鼓** — 256×192 楚漆鼓架、凤纹鼓面与鎏金鼓钉（**`2.22 ms` / `163` 色**，古乐革音） |
| `xuanji_sheng_pipes.wasm` | `2,114 B` | **汉唐凤翼芦笙** — 256×192 漆斗吹嘴、双翼十三簧管与鎏金箍圈（**`1.99 ms` / `290` 色**，**古乐十绝 · 八音匏音**） |
| `xuanji_jade_bi.wasm` | `1,794 B` | 良渚宋韵玉璧云雷纹浮雕（和田羊脂 / 龙泉青玉 / 墨玉玄璧 / 古沁黄玉） |
| `xuanji_bronze_mirror.wasm` | `2,311 B` | **汉唐瑞兽青铜镜** — 256×192 圆钮、瑞兽浮雕、铭文带与锯齿镜缘（**`1.69 ms` / `1,067` 色**，**40 台神血 Wasm / 64 台 Wasm 满贯**） |
| `xuanji_jade_cong.wasm` | `2,183 B` | **良渚神人兽面玉琮** — 256×192 外方内圆、转角射面弦纹与神人兽面微雕（**`2.38 ms` / `1,559` 色**，**璧琮礼天地 · 90 模块镇馆礼器**） |
| `xuanji_celadon_vase.wasm` | `2,254 B` | **宋代龙泉青瓷贯耳瓶** — 256×192 弦纹贯耳、紫口铁足、冰裂开片与红木底座（**`1.89 ms` / `436` 色**，4 套官窑青釉） |
| `xuanji_jue_vessel.wasm` | `2,568 B` | **商周青铜饕餮三足爵杯** — 256×192 长流翘尾、双伞柱、饕餮云雷纹与三锥足（**`3.04 ms` / `1,097` 色**，4 套商周古铜包浆） |
| `xuanji_gourd_vase.wasm` | `2,226 B` | **景德镇青花葫芦瓶** — 256×192 福禄双腹、缠枝青花、束腰朱绦与红木底座（**`1.74 ms` / `679` 色**，4 套御窑名釉） |
| `xuanji_jade_flute.wasm` | `2,003 B` | **汉唐白玉龙纹横笛** — 256×192 吹孔膜孔六音孔、鎏金铜箍与朱红流苏（**`2.48 ms` / `323` 色**，**玉笛飞声 · 45 台神血 Wasm**） |
| `xuanji_imperial_seal.wasm` | `2,824 B` | **百器大成·传国玉玺** — 256×192 盘龙玉钮、金镶玉角、朱砂篆徽与锦缎御台（**`1.91 ms` / `692` 色**，**第 100 模块 / 第 70 台 Wasm 镇馆至尊**） |
| `xuanji_bronze_bell.wasm` | `2,823 B` | **礼乐金声·曾侯乙编钟** — 256×192 朱漆木架、三枚甬钟、枚乳阵列与铜兽足座（**`3.60 ms` / `443` 色**，**第 102 模块 / 第 71 台 Wasm**） |
| `xuanji_stone_chime.wasm` | `2,586 B` | **金声玉振·华夏特磬** — 256×192 花梨木架、倨句特磬、朱红丝绦、云雷金纹与紫檀磬槌（**`2.22 ms` / `393` 色**，**第 104 模块 / 第 72 台 Wasm**） |
| `xuanji_incense_burner.wasm` | `2,688 B` | **瑞霭清烟·错金博山炉** — 256×192 镂空峰峦盖、承盘莲足、错金云纹与瑞霭清烟（**`3.16 ms` / `273` 色**，**第 106 模块 / 第 73 台 Wasm**） |
| `xuanji_celestial_globe.wasm` | `2,738 B` | **浑天璇玑·鎏金天球仪** — 256×192 四龙铜座、子午黄道环与北斗七星璇玑星仪（**`2.69 ms` / `1,080` 色**，**第 108 模块 / 第 50 台神血 Wasm 双满贯**） |
| `xuanji_bronze_sword.wasm` | `2,668 B` | **越王神剑·青铜菱格宝剑** — 256×192 菱格暗纹剑身、嵌松石剑格、玉剑首与朱漆剑架（**`1.88 ms` / `569` 色**，**第 110 模块 / 第 75 台 Wasm**） |
| `xuanji_lacquer_kintsugi.wasm` | `1,941 B` | 宋代大漆金缮裂缝修复美学引擎 |
| `xuanji_brocade_weave.wasm` | `1,778 B` | 宋锦经纬织造纹样直绘 |
| `xuanji_ge_celadon.wasm` | `1,736 B` | 哥窑金丝铁线开片青瓷釉面模拟 |
| `xuanji_ink_landscape.wasm` | `1,846 B` | `640×320` 宋韵青绿山水长卷（`~8.1 ms` 单卷直绘） |
| `xuanji_seal_carver.wasm` | `2,194 B` | 金石古印朱文/白文仿古印泥篆刻引擎 |
| `xuanji_solar_astrolabe.wasm` | `1,626 B` | 二十四节气铜金浑天星盘实时推演 |
| `xuanji_silk_ink.wasm` | `1,264 B` | 宋韵宣纸流云暗纹引擎 |
| `xuanji_orbit.wasm` | `1,977 B` | 48 颗宋韵粒子 60 FPS 定点引力轨道引擎 |
| `xuanji_cymatics.wasm` | `1,197 B` | 宫/商/角/徵/羽五音二维克拉尼水纹共振引擎 |
| `xuanji_wuyin_dsp.wasm` | `1,558 B` | **432 Hz 五音疗疾声律 DSP** — Bhaskara 定点正弦 + 颂钵泛音 + 古琴拨弦，直出 16-bit 无损 `.wav` |
| `xuanji_ink_sparkline.wasm` | `1,572 B` | 水墨微趋势折线图直绘引擎 |
| `xuanji_smooth_scroll.wasm` | `744 B` | 临界阻尼弹簧平滑滚动微引擎（8 路并发容器） |
| `xuanji_frame_governor.wasm` | `129 B` | 极简滚动让帧调度器（仅 **129 字节**） |

> 另保留 **4 个神血原生 x86-64 ELF 回退引擎**（`xuanji-vault-audit`、`xuanji-sys-pulse`、`xuanji-gallery-gen`、`xuanji-ink-ledger`，单文件 `263,512 B`），与 12 个 Grace 原生引擎构成双保险灾备矩阵。

---

## 🎯 璇玑最刺激、最硬核的产品卖点

- **零填直出 · 拒绝参数地狱**：打开即用，按钮说明严控 5 字以内，宋韵「宣纸青 `#f6f1e7` · 青瓷玉 `#3f6659` · 铜金 `#c9a96a` · 朱砂 `#b64234`」东方器物审美贯穿全界面。
- **双引擎互备 · 真零外部依赖**：核心计算全部落在自举原生 ELF 与 Wasm32 微引擎中，不靠云端 API、不靠重型浏览器插件，断网一样能出画、出五音 `.wav`、做 SHA-NI 哈希审计与生成离线画廊。
- **东方文化 × 现代计算机科学极致结合**：把**宋代四君子（梅兰竹菊）**、**岁寒三友（松竹梅）**、**出水清莲**、**曾侯乙青铜编钟**、**哥窑金丝铁线**、**良渚玉璧**、**大漆金缮**、**五音疗疾 432 Hz** 与 **二十四节气浑天星盘** 全都写成了几百到两千字节的纯定点 Wasm32 程序。
- **真·系统级流畅度治理**：专为 Linux `webkit2gtk-4.1` 软件合成调优——24 ms 错峰渐进水合（页签关闭/切换立即通过 `hydrationToken` 取消）、全局关闭离屏 `backdrop-filter`、`content-visibility: auto` 按需渲染、`!document.hidden` 后台零空转。
- **全本地自主智能体闭环**：配合本地 **Qwen4-35B-A3B（ROCm）**、**Fascon v1.0.0（28 大原生支柱 / AVX2 向量检索）**、**NIST FIPS 204 后量子 `ML-DSA-65` 溯源** 与 **Turso/SQLite 双引擎 SQL 加速**，从灵感捕捉、知识沉淀、多智能体 DAG 编排、成片母带制作到资产密码学存证全链路本地闭环。
- **Arch / CachyOS 原生秒级发版**：`PKGBUILD` 全自动打包 `xuanji-desktop` + 9 个 `/usr/bin/xuanji-grace-*` + 26 台 `dist/wasm/*.wasm` + 4 个神血回退二进制，`makepkg -f && pacman -U` 一气呵成（总安装体积仅 `31.95 MiB`）。

---

## 🛠️ 原有核心底座与历史里程碑

**状态快照（2026-12-22）**：**五大一键生产力线 & 八脉协同引擎全面贯通** — 客户端重组为零术语、零前置准备的五条端到端一键产线（覆盖零创意机会猎手、6 种产品原型、无人巡航与全路由 CORS 流式直连），内置 **确定性 DAG 波次规划器**（`dag_scheduler` · GPU 串行 / CPU 并行 · `muse plan-draft`）、**统一体检中枢**（`muse pulse` / `muse probe` · 对齐本地 Qwen4 `:8081`）、**状态 API 智能 Gzip 压缩与热路径导入提升**、**「璇玑 Atelier」黑金玻璃拟态设计系统**，以及 **Arch Linux `.pkg.tar.zst` 原生打包发行矩阵**；核心规模已达 **530** 个 `src/muse/*.py` 模块与 **416** 个测试套件。

**原生内核基准（2026-12-14）**：**Fascon v1.0.0 统一原生内核（ABI `v10007` · 28 大原生支柱 · `324 KB` 零外部依赖 DLL）Phase 1–6 极限重构全线合流（Phase 6 本机实测：50 万×64 向量 4×4 AVX2 原生球面 K-Means+计数排序 IVF 聚类 48.88 ms / 1,023 万 rows/s 较 NumPy+OpenBLAS 3.32× 且 Top-10 检索 0.10 ms、5 万记忆独立 CSR 倒排建索引 38.71 ms / 129.2 万 docs/s 较 Python 62.47× 且查询 0.52 ms、1920×1080 单遍 AVX2 通道化 RGB 签名 2.615 ms / 792.8 MPix/s 较 Pillow 12.57×、1080×1920 PIL `map_buffer` 零拷贝蒙版混合 1.067 ms 较 Pillow 15.41×）**（音视频 DSP / 耦合相量音频合成 / L1 滑窗高光检测 / 人脸镜头防抖 / 单遍 RGB 封面质检 / 商机雷达双 SimHash 预滤 / 拉普拉斯视觉 / 零拷贝 CSR 知识图谱 BFS / RRF & 64 位 SWAR SimHash / NIST FIPS 204 后量子 `ML-DSA-65` 溯源 + 6 平台 9 目标自动原生编译含 Win/macOS/Linux/ChromeOS/Android/iOS） · **Muse 灵境 `immortal-v0.3.2`** 跨平台自适应客户端发布（Windows `.exe` / macOS `.dmg` / Linux & ChromeOS `.deb` & `.rpm` / Arch `.pkg.tar.zst` / 安卓与鸿蒙 `.apk` / iOS `.ipa`） · 本地 **Qwen4-35B-A3B（AD-IQ3_S ROCm）** + **CosyVoice3 / 粤语离线 TTS & ASR / Wan 2.1** 全链路打通。

本介绍严格按 **「已验证 / 已实现待验收 / 持续演进 / 规划中」** 诚实分层，不把路线图包装成现成能力。“意识体”等表述仅作架构比喻与品牌愿景，**不代表软件具备主观意识**。

[全球顶尖技术全景榜](#全球顶尖技术全景榜按技术含金量与工程突破力排名) · [界面预览](#界面预览桌面端与移动端自适应) · [全平台下载](#全平台安装包下载) · [愿景蓝图](#愿景蓝图) · [核心定位](#一muse-是什么) · [最新状态速览](#二当前状态速览2026-12-14) · [核心能力全景](#三核心能力全景) · [快速开始](#五快速开始)

---

## ✨ 2026-12-22 重大演进：从「强大工具箱」迈向「工业级自主工坊」

| 维度 | 升级亮点 | 工程与体验价值 |
| :--- | :--- | :--- |
| **五线一键协同** | 客户端重组为 5 条零门槛一键生产力线（支持 `Alt+1`–`Alt+5` 瞬切与 `Alt+R` 全局刷新），打通机会猎手、6 大产品原型、无人巡航与八脉协同引擎，补齐全路由 CORS 头 | 打开即用，键盘党毫秒切线，告别跨模块手动拼接与 `Load failed` |
| **确定性 DAG 编排** | 上线 `dag_scheduler`（GPU 串行 / CPU 并行）、意图编排 `muse plan-draft`、What-If 显存解锁与冗余依赖一键精简 | 多智能体复杂任务可视化预演、可复现、可审计 |
| **「璇玑 Atelier」审美升级** | 黑曜石磨砂玻璃拟态（`backdrop-filter`）、黄铜金内高光与金缮渐变主标题、入场呼吸动效、微物理阻尼按钮、表单内阴影与空态层次，**5/5 生产力线全面统一**（`SynergyCommandHub` / `OneButtonVideoLine` / `KnowledgeView` / `MoneyCenterView` / `ImmortalRealmView`） | 从功能控制台跃升为兼具东方气韵与现代秩序感的桌面艺术品 |
| **控制面与体检极致提效** | 状态 API 模块级导入提升 + 单次 URL 解析 + `>= 1 KB` 透明 `gzip` 压缩（含 `Vary` 精确协商）；`system_pulse` 三端口并发探测 + `lru_cache` + 3s TTL 缓存；前端 `api.js` 并发 GET 在途去重 | 大载荷传输体积直降 70%–85%，高频体检轮询 `< 0.01 ms`，并发请求零重复击穿，运行与商机日志倒序分块尾读保持 **O(limit)** |
| **全平台发行补完** | 新增 Arch Linux `PKGBUILD` 与 `.pkg.tar.zst` 自动发行矩阵，桌面端环回代理直连与 Linux `h264_vaapi` 探测 | 原生覆盖 Windows / macOS / Arch / Debian / Fedora / Android / 鸿蒙 |
| **成片母带级画质升级** | 全编码器统一注入 **Rec.709** 色彩元数据（防平台转码发灰偏色）；`libx264` 升级为 `medium / CRF 17 / aq-mode=3 / psy-rd`（单镜头返工同规格对齐），`h264_amf`（`qp 20/22`）与 `h264_vaapi`（`qp 19`）同步 High@L4.1；兜底缩放启用 `lanczos`；母带音频升至 **AAC `256 kbps / 48 kHz`** | 消除暗场色带与返工色差，人声通透、字幕边缘更锐利；分镜保留导演动态运镜与弹性节奏，强化防伪影负面约束 |
| **视频内容质量全链路升级** | 黄金前 3 秒套话剥离与 `0–100` 钩子评分（`video_script_director`）、相邻不重复运镜轮换、电影级分镜负向词自动继承（`video_prompt_composer`）、说话人样式保持的克制金 ASS 字幕高亮与防越界钳制（`video_hyperfusion_engine`）、广播级 `CPS` / 闪屏 / 行宽可读性遥测（`subtitle_review`）、双人播客换人标点停顿节奏（`podcast_dialogue_director`）及连续同情绪反平淡微调（`voice_emotion_director`） | 从脚本留存、画面稳定、字幕可读到人声呼吸感全面拉齐工业级短片标准 |
| **Turso (`pyturso`) 双引擎 SQL 加速** | 新增 `src/muse/turso_sql.py`（支持 `MUSE_SQL_ENGINE=auto|turso|sqlite`、MVCC `BEGIN CONCURRENT` 并发写与 `system_pulse` 实时状态遥测），已迁移 **17 个核心库**（注册表、双轨记忆、运行时、供应商、账本、任务、主动引擎、灵境存储、媒体合成等）并补齐复合覆盖索引与冗余回查消除；回退 `sqlite3` 自动启用 `WAL / 64 MiB cache / 256 MiB mmap / NORMAL` | 零依赖即刻提速读写并降低锁争用，安装 `pyturso` 后自动零改代码启用 Rust MVCC 引擎 |

> **桌面端全局快捷键**：`Ctrl/Cmd + K` 打开指令面板 · `Alt + 1`～`Alt + 5` 瞬切五大生产力线 · `Alt + R` 全局刷新 · `Esc` 关闭浮层

---

## 全球顶尖技术全景榜（按技术含金量与工程突破力排名）

Muse 并非单一脚本或套壳工具，而是把全球最前沿的**区域内存安全系统语言、NIST 后量子密码学、消费级 GPU 稀疏 MoE 大模型、Rust 跨平台客户端、离线视频/语音生成大模型与工业级编译/媒体引擎**深度熔炼于同一条本地优先闭环之中。以下按**技术代差与工程突破力**从高到低排名，逐一注明来源、实测贡献与架构作用：

| 排名 | 评级 | 顶尖核心技术 | 项目 / 标准来源 | 对 Muse 的核心贡献（实测数据） | 在系统中的关键作用 |
| :---: | :---: | :--- | :--- | :--- | :--- |
| **#1** | `S+` | **Fascon v1.0.0 区域内存安全系统语言 & 统一原生计算内核（ABI `v10007` · 28 大支柱）** | [`super-clutch/Fascon-programming-language`](https://github.com/super-clutch/Fascon-programming-language) | 编译为 `324 KB` 零外部依赖独立库 `muse_fascon_core.dll`（静态消除 **75** 处边界检查、**0** 生命周期标注、`bump_arena` O(1) 批量释放）；实机核心热路径全面提速：语音侧链闪避 **88.7×**（14,858× 实时）、任务调度与 DAG 校验 **86×–89×**、5 万文档 CSR 倒排独立建索引 **62.47×**（129.2 万 docs/s）、人脸镜头速度钳位防抖 **68.7×**、商机雷达 500–5,000 行 SimHash 预滤 **44.2×**、1 小时音频滑窗中位数+MAD 高光打分 **43.4×**、64 位 SWAR SimHash 近似去重 **39.7×**、PIL `map_buffer` 零拷贝蒙版混合 **15.41×**（0 LSB）、单遍 AVX2 通道化 RGB 视觉签名 **12.57×**（792.8 MPix/s）、耦合相量音频合成 **5.0×–17.6×**（超越 NumPy 且 0–1 LSB 误差）、单遍帧亮度诊断 **11.97×**、音频响度/真峰值扫描 **10.08×**、单遍 RGB 封面质检 **9.04×**、播客声道重采样混音 **6.36×**、PCM16 软拐点母带整形 **6.18×**、拉普拉斯清晰度方差 **4.42×**、零拷贝 CSR 知识图谱 BFS **4.23×**、50 万向量 4×4 AVX2 原生球面 K-Means IVF 聚类 **3.32×**（1,023 万 rows/s） | Muse 的**原生超算心脏**。将音视频 DSP、实时音频合成、视觉质检、商机去重、任务队列调度、知识星图拓扑计算与十万至五十万级记忆混合检索全部下沉至无 GC、无边界检查开销的硬件级 C11/SIMD 原生内核，并由 GitHub Actions 自动产出 6 平台 9 目标原生二进制 |
| **#2** | `S+` | **NIST 后量子数字签名（ML-DSA-65）+ FIPS 202 SHA3-256 / SHAKE256 + RFC 8439 ChaCha20-Poly1305** | [NIST FIPS 204](https://csrc.nist.gov/pubs/fips/204/final) · [NIST FIPS 202](https://csrc.nist.gov/pubs/fips/202/final) · [IETF RFC 8439](https://datatracker.ietf.org/doc/html/rfc8439)（经 Fascon `FASCON2_CRYPTO` 原生实现） | 在 `muse_pqc_crypto.fsc` 与 `src/muse/fascon_provenance.py` 实现恒定时间、`#[secret]` 栈内存自动清零的 `ML-DSA-65` 后量子签名（`pk=1952 B / sk=4032 B / sig=3309 B`）、批量文件 `SHA3-256` 防篡改证据链与 `ChaCha20-Poly1305` AEAD 本地保险库 | Muse 的**抗量子安全与资产防伪护盾**。为每个发布包 `manifest.json` 注入可验证的后量子溯源签名，并以零明文泄露保护本地密钥与凭证 |
| **#3** | `S+` | **Qwen4-35B-A3B 稀疏混合专家（MoE）大模型 + llama.cpp ROCm 异构推理** | [Alibaba Qwen (`QwenLM`)](https://github.com/QwenLM) · [`ggml-org/llama.cpp`](https://github.com/ggml-org/llama.cpp) · [`lemonade-sdk/llamacpp-rocm`](https://github.com/lemonade-sdk/llamacpp-rocm) | 通过 `AD-IQ3_S` 量化、`--moe-cache-mib`、KV `q4_0`、MTP-1 与 CPU 词表卸载，在消费级 12 GB AMD RX 6750 GRE 显存上跑通 35B MoE 思考与视觉模型，并自动将脱敏推理链落盘至 `MindJournal` | Muse 的**本地自主思考大脑**。驱动 `MindLoop` 意识主循环、本地任务规划、意图路由与决策建议，彻底告别云端依赖与数据外流 |
| **#4** | `S+` | **Rust 系统级运行时 + Tauri v2 安全桌面壳 + egui / eframe 原生 GPU 客户端** | [`rust-lang/rust`](https://github.com/rust-lang/rust) · [`tauri-apps/tauri`](https://github.com/tauri-apps/tauri) · [`emilk/egui`](https://github.com/emilk/egui) | 三线落地：`src-tauri/` 正式发行桌面壳（严格 `ipc:` CSP + 内置 sidecar + Win/macOS/Linux 安装包）；`immortal-rust-ui/` 零 WebView 依赖国风自适应客户端（Win/macOS/Arch/Linux 单二进制）；`crates/muse-skill-core` & `crates/muse-native-dsp` 确定性原生技能与 DSP 库 | Muse 的**内存安全跨平台客户端与原生技能基座**。提供超低内存占用的原生桌面体验与开箱即用的全平台分发形态 |
| **#5** | `S` | **Wan 2.1（通义万相 2.1）本地视频生成大模型 + ComfyUI 工作流编排** | [`Wan-Video/Wan2.1`](https://github.com/Wan-Video/Wan2.1) · [`comfyanonymous/ComfyUI`](https://github.com/comfyanonymous/ComfyUI) | 实机打通 `S0`–`S3` 四档质量梯度（`WAN21_QUALITY_TIERS`）、多镜头自动时长匹配合流与 SQLite WAL GPU 独占租约，实机产出 `832×480` 全解码通过成片 | Muse 视频工厂的**本地 AI 摄影棚**。在消费级 GPU 上离线生成可控分镜素材，并与 LLM 共享显存而零冲突 |
| **#6** | `S` | **超融合多引擎神经语音合成矩阵（CosyVoice3 / IndexTTS-2 / SoulX-Podcast / Piper / Canto-TTS）** | [`FunAudioLLM/CosyVoice`](https://github.com/FunAudioLLM/CosyVoice) · [`index-tts/index-tts`](https://github.com/index-tts/index-tts) · [`Soul-AILab/SoulX-Podcast`](https://github.com/Soul-AILab/SoulX-Podcast) · [`rhasspy/piper`](https://github.com/rhasspy/piper) | 融合高表现力普通话演播、细粒度情绪与停顿标记（`voice_emotion_director`）、双人播客对话编排（`podcast_dialogue_director`）与 48 kHz 离线粤语合成，无缝直连 Fascon 原生 `-16 dBFS` 母带混音 | Muse 的**影视级全离线配音演员团**。为短视频旁白、知识播客与多方言内容赋予接近真人的自然韵律与情绪起伏 |
| **#7** | `S` | **Faster-Whisper（CTranslate2）+ Whisper Cantonese 离线词级语音识别与字幕引擎** | [`openai/whisper`](https://github.com/openai/whisper) · [`SYSTRAN/faster-whisper`](https://github.com/SYSTRAN/faster-whisper) · [`alvanlii/whisper-small-cantonese`](https://huggingface.co/alvanlii/whisper-small-cantonese) | 离线生成普通话与粤语词级 `.srt` / ASS 卡拉 OK 硬字幕（实机粤语 `CER=0.1304`），驱动自动对口型校验与成片听审回检 | Muse 的**听觉校验官与字幕师**。实现音画时长精准匹配、零人工打轴与自动化语音清晰度质检 |
| **#8** | `A+` | **Svelte 5（Runes 细粒度响应式）+ Vite 7 + TypeScript 5.9 实时主控台** | [`sveltejs/svelte`](https://github.com/sveltejs/svelte) · [`vitejs/vite`](https://github.com/vitejs/vite) · [`microsoft/TypeScript`](https://github.com/microsoft/TypeScript) | 无虚拟 DOM 运行时开销，支撑十维意识星图（`consciousness-map`）、视频工厂与 **Fascon 原生内核实时状态面板**（13 大支柱 + 5 路实机探针，108 项前端单测 0 告警） | Muse 的**全景战术驾驶舱**。让任务 DAG、推理摘要、原生算子延迟与人工审批门禁实时透明可控 |
| **#9** | `A+` | **FFmpeg（AMD AMF 硬件编解码 + Windows AppContainer 沙箱）+ OpenCV + Remotion** | [`FFmpeg/FFmpeg`](https://github.com/FFmpeg/FFmpeg) · [`opencv/opencv`](https://github.com/opencv/opencv) · [`remotion-dev/remotion`](https://github.com/remotion-dev/remotion) | FFmpeg 提供 `h264_amf`/`hevc_amf`/`av1_amf` 硬件加速与 11 场景音视频 QA 门禁（AppContainer + Job Object 沙箱隔离）；OpenCV 与 Fascon 协同视觉诊断；Remotion 驱动代码级可复现动效 | Muse 的**工业级后期剪辑与封装产线**。保障黑帧检测、响度合规、动效渲染与成片封装的高效与安全 |
| **#10** | `A+` | **SQLite WAL 原子并发内核 + Obsidian 知识图谱镜像 + Research Wiki** | [`sqlite/sqlite`](https://github.com/sqlite/sqlite) · [Obsidian](https://obsidian.md) | `BEGIN IMMEDIATE` 原子领取、租约心跳与 fencing 令牌支撑唯一 `MuseCommander` / `TaskQueue`（105 分钟 O(1) 压测通过）与 User/Agent 双轨记忆隔离，单向哈希镜像至 Obsidian Vault | Muse 的**不可篡改持久化记忆中枢**。零外部数据库运维即可实现崩溃恢复、严格记忆隔离与长期知识复利 |
| **#11** | `A+` | **现代 Agentic 技能协议与隐蔽采集生态（DemoLab Agent Skills / Scrapling / Playwright / OpenCode）** | [Agent Skills](https://agentskills.io) · [`D4Vinci/Scrapling`](https://github.com/D4Vinci/Scrapling) · [`microsoft/playwright`](https://github.com/microsoft/playwright) · [`anomalyco/opencode`](https://github.com/anomalyco/opencode) | 集成 `deep-research` / `gemini-frontend-design` 只读指导技能、抗反爬网页抓取与浏览器自动化能力，受 Commander 最小权限门禁约束 | Muse 的**公网触角与工程协作接口**。驱动零种子商机发现、多源研究与受控软件自造 |
| **#12** | `A` | **Python 3.11+ 零膨胀标准库编排内核 + NumPy 向量化基线 + PyInstaller 独立冻结** | [`python/cpython`](https://github.com/python/cpython) · [`numpy/numpy`](https://github.com/numpy/numpy) · [`pyinstaller/pyinstaller`](https://github.com/pyinstaller/pyinstaller) | 编排 530 个核心模块，核心层坚持标准库零膨胀、无原生 DLL 时优雅回退至 NumPy/纯 Python，并经 PyInstaller 冻结为免 Python 的 `muse-engine` sidecar | Muse 的**全栈胶水神经中枢**。把 Fascon、Rust、大模型与媒体引擎统一编排为可审计、可测试、跨平台的本地系统 |

---

## 界面预览（桌面端与移动端自适应）

<p align="center">
  <img src="docs/assets/muse-preview.png" alt="Muse 灵境桌面端与鸿蒙安卓自适应预览" width="100%" />
</p>

- **宽屏桌面端**：左侧导航 + 今日干支/五行主气 + 3 件无压小确幸 + 东方传统色谱（支持一键导出 16:9 壁纸与 CSS）+ 灵宠小剧场与 `Ctrl+K` 快捷指令面板。
- **窄屏 / 平板 / 鸿蒙 & 安卓移动端**：视口宽度 `< 860px` 自动切换为底部触控导航栏与单列自适应视图，内置 3 分钟五行调息与离线灵感手札。

## 愿景蓝图

<p align="center">
  <img src="docs/assets/muse-vision.png" alt="Muse 愿景蓝图" width="100%" />
</p>

## 全平台安装包下载

前往 [**GitHub Releases**](https://github.com/chenhubing1994dev/muse/releases) 获取最新分类发行包（含图标与 `SHA256SUMS.txt` 校验）：

| 平台 | 安装包格式 | 说明 |
| :--- | :--- | :--- |
| 🪟 **Windows** | `.exe` 安装包 | NSIS 图形向导安装，带桌面/开始菜单图标与卸载程序 |
| 🍎 **macOS** | `.dmg` 镜像 | Apple Silicon (M 系列) 与 Intel 双架构，原生 `.app` + `.icns` 图标 |
| 🐧 **Arch Linux 专版** | `.pkg.tar.zst` + `PKGBUILD` | 官方 `archlinux:base-devel` 原生构建，`pacman -U` 一键安装 |
| 📦 **Linux / ChromeOS** | `.deb` & `.rpm` | 覆盖 Debian / Ubuntu / ChromeOS Crostini 与 Fedora / openSUSE / RHEL |
| 📱 **安卓 & 鸿蒙 (HarmonyOS)** | `.apk` 安装包 | 离线自适应移动端应用，支持手机、平板与折叠屏 |

---

## 一、Muse 是什么

Muse 是一个由创造者发起的**本地优先长期智能体系统**。区别于单轮聊天助手或松散拼接的多机器人集合，Muse 以唯一的 **Muse Commander** 为权威调度与审批中枢，将 **感知与灵感 → 双轨记忆与研究 → 本地思考规划 → 专家分工执行 → 视频/软件创作交付 → 独立审查与经验固化** 串联进同一条可追溯、可审计的闭环。

- **桌面端与 CLI 快速入口**：Windows 正式桌面安装包由根目录 `src-tauri/`（Tauri v2 + Rust + 内置 sidecar + NSIS）构建；命令行用户可查阅 [`docs/MUSE_CLI_GUIDE.md`](docs/MUSE_CLI_GUIDE.md)（含 43 个精选子命令与独立绿色版 `muse.exe` 用法）。
- **产品宪章（五大支柱）**：灵感与记忆根基、超融合研究与代码进化、唯一 Commander 与专家调度、资源感知并行引擎、万象超融合与灵感变现实。完整宪章见 [`docs/VISION.md`](docs/VISION.md)、[`docs/MUSE_CONSTITUTION.md`](docs/MUSE_CONSTITUTION.md) 与 [`docs/PROJECT_PROMETHEUS.md`](docs/PROJECT_PROMETHEUS.md)。

---

## 二、当前状态速览（2026-12-14）

| 成熟度 | 核心能力 | 实测证据 |
|---|---|---|
| **已验证** | **Fascon v1.0.0 统一原生内核（Phase 1–3 · ABI `v10004` · 13 大支柱）**：双单元编译（`muse_compute_core.fsc` + `muse_pqc_crypto.fsc`）产出 `168 KB` 零外部依赖 `muse_fascon_core.dll`（静态消除 45 处边界检查）；已接入 `TaskQueue` 实时 DAG 环检测与 4096 槽调度镜像、`video_audio_mix` 原生 WAV 闪避与 `-16 dBFS` 母带、`video_visual_quality` / `video_motion_diagnostics` 单遍拉普拉斯清晰度与帧间突变检测、`cyber_cosmos_knowledge` 零拷贝 CSR 知识图谱 BFS、`memory` RRF 混合重排与 64 位 SWAR SimHash 近似去重、`video_publish_package` 后量子 `ML-DSA-65 + SHA3-256` 溯源与防篡改证据链，以及前端 `FasconCorePanel.svelte` 13 支柱监控与 5 路实机探针<br>**唯一 Commander 与任务内核**：`MuseCommander` / `TaskQueue` / `PhilosophyStore`（L0–L4 规划执行分离、SQLite WAL 租约/心跳、fencing、崩溃恢复与 105 分钟 O(1) 压测）<br>**本地 Qwen4-35B-A3B 思考引擎与可观测性**：`MindLoop`、`local_planner`、`local_llm_advisor`、`chat_cli`、`autonomy`、`intake_runtime` 全仓统一走 `config/muse.toml` 本地回环路由并绕过系统代理；`ModelChatResult.reasoning_content` 经脱敏限长摘要写入 `MindJournal` 与只读接口 `GET /api/v1/mind/state`，并在 `consciousness-map` 控制台展示单步耗时与推理摘要<br>**视频工厂端到端交付闭环**：Dashboard 视频工厂、11 场景音视频 QA 门禁、单镜头无损返工、人工视觉/听审 7 状态审批、全链 SHA-256 + 后量子 `ML-DSA-65` 溯源绑定、双线程原子打包与 ZIP 安全校验<br>**商业自主运营闭环（CP022–025）**：零种子公网实时商机发现与去噪/候补池自动补足、7 维评分/否决引擎、粤语科技短视频 + 数字产品双流水线、`RevenueLedger` 账本对账 + 4 平台 `draft_only` 门控、反馈信号权重校准与 `ImprovementStore` 待审提案（已结算收入如实 `US$0.00`）<br>**治理与多端构建**：Omega 路由自动 AST 治理探针（`L4.12`，`DEBT_CEILING = 0`）、统一 CLI `muse`、`crates/muse-skill-core` & `crates/muse-native-dsp` Rust 原生库、Tauri v2 与 `immortal-rust-ui` 多端构建 | Fascon Phase 1–3 专项与关联回归 **184 passed（45.08s）**、前端 `svelte-check` **0 errors / 0 warnings** & `node --test` **108/108 PASS**、隔离 Vite 构建 **187 模块 PASS**；全仓 `scripts/run_all_checks.py` 基线覆盖 **3,583+ 用例 + 337 subtests**；`pre_github_sync_audit.py` **0 findings**；本地思考引擎实机复测 `MindLoop.perceive()` **36.75s**、`local_llm_advisor` 直连 Qwen4-35B-A3B **39.42s** 且自动释放显存 |
| **已实现待完整验收** | Apple Silicon / Linux CUDA 实机语音合成（IndexTTS-2 MLX / SoulX-Podcast）；OpenMotion Studio 多镜头恢复与人工听感/视觉终审。<br>*(注：2026-12-09/10 本机 Windows 已全线通关：① Wan 2.1 1.3B `S0`–`S3` 四档真机梯度接入 `WAN21_QUALITY_TIERS`；② 离线粤语 ONNX TTS `canto-tts-nano` 48 kHz 实机合成 `9.05s`；③ 离线粤语 Whisper ASR `alvanlii/whisper-small-cantonese` 词级 `.srt` 硬字幕 + Wan 2.1 自动时长匹配合流管线 `cantonese_wan21_composer.py` 产出 `11.68s` `832×480` 硬字幕成片，`CER=0.1304`、`full_decode_ok=true`)* | 详见 [`docs/PROGRESS_B400_TTS_HYPERFUSION.md`](docs/PROGRESS_B400_TTS_HYPERFUSION.md) 与 [`docs/PROGRESS_B399_OPENMOTION_STUDIO_RENDER_QA.md`](docs/PROGRESS_B399_OPENMOTION_STUDIO_RENDER_QA.md) |
| **持续演进** | 意识主循环 `muse-mind` 与 Research Wiki 知识缺口联动；Autoresearch 沙箱假设实验与异体审查晋升；FFmpeg Windows AppContainer + Job Object 沙箱；预同步零密钥泄露审计 | 详见 [`CHANGELOG.md`](CHANGELOG.md) 与 [`docs/AUTONOMY_LOG.md`](docs/AUTONOMY_LOG.md) |
| **规划中** | 经用户明确授权的外部平台 OAuth/API 真实发布、投放与真实收款；Android APK/AAB 与 iOS/macOS 构建验收；动态插件 WASM 隔离执行；公网部署与反向代理安全验收 | 外部商业发布与收款默认 `draft_only` / `waiting_approval`，未经人工授权绝不执行 |

---

## 三、核心能力全景

### 1. 唯一 Commander、任务队列与多角色 DAG
- **Muse Commander** 统一管理目标、权限、预算、审批、取消与验收；不新增平行调度器或重复队列（Ruflo、dsh、Party 等仅在授权范围内作适配器）。
- **SQLite WAL 持久化任务引擎**：支持 `BEGIN IMMEDIATE` 原子领取、租约与心跳续租、过期回收、有限重试与 fencing 防护；多角色 DAG 支持依赖校验与安全回退（`max_workers=32` 为架构硬上限，实际并发受真实 CPU/RAM 与显存约束）。
- **独立审查门禁**：Reviewer 与 Builder 身份分离，高危或外部动作必须经人工审批。详见 [`docs/AGENT_COMMANDER.md`](docs/AGENT_COMMANDER.md) 与 [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)。

### 2. 本地思考引擎与可观测意识循环（`muse-mind`）
- **消费级 12 GB 显存跑 35B MoE**：提供针对 Windows + AMD ROCm（如 RX 6750 GRE 12 GB + Zen4）的 `Qwen4-35B-A3B`（`AD-IQ3_S`）启动模板 [`scripts/start_qwen4_rocm_example.bat`](scripts/start_qwen4_rocm_example.bat)，结合 `token_embd` 卸载 CPU、`--moe-cache-mib 5500`、KV `q4_0`、MTP-1 与 `-lzm on` 实现本地全功能推理与视觉理解。
- **全仓统一本地路由**：`MindLoop`、`local_planner`、`local_llm_advisor`、`chat_cli`、`autonomy`、`intake_runtime` 均从 `config/muse.toml` 自动解析回环端点并强制绕过系统代理；无模型时自动退回确定性规则路径。
- **思考链脱敏落盘与 Dashboard 可见**：每次模型决策自动捕获 `ModelChatResult.reasoning_content` 与耗时 `latency_ms`，经敏感信息（Token/Key/路径/邮箱）脱敏与限长裁剪后写入 `data/mind/journal.sqlite3`，通过只读接口 `GET /api/v1/mind/state` 暴露并在「十维意识星图（`consciousness-map`）」中直接查看。

### 3. 双轨记忆、多源研究与 Research Wiki
- **双轨记忆隔离**：User Track（用户确认事实）与 Agent Track（工作经验）分存，禁止将 Agent 推测自动写入用户事实；SQLite 为权威源，Obsidian Vault 仅作单向哈希审计镜像。
- **Research Wiki 知识图谱**：支持 `idea / claim / source / experiment / decision / failure` 节点及 `supports / refutes / alternative / tested_by / addresses_gap` 关系；内置只读审计工具 `muse-research-wiki-audit`（`mode=ro`）。
- **灵感与玄学边界**：易经、紫微斗数、奇门遁甲、大六壬等传统术数仅用于文化象征与假设生成，输出一律标注为「待验证假设」，绝不充当事实依据或绕过测试与审批。

### 4. 视频生产线与本地 TTS 超融合
`选题 → 研究 → 脚本/分镜 → 素材 → 视频生成 → 剪辑包装 → 质量检查 → 产品交付 → 发布复盘`

- **本地生成与硬字幕合流**：支持 Wan 2.1（`S0`–`S3` 四档质量梯度）/ ComfyUI 镜头生成、离线粤语 ONNX TTS（`canto-tts-nano`）、Whisper 词级 `.srt` 硬字幕烧录、FFmpeg 编码包装与 Remotion 动效，输出 MP4 + 工程 ZIP + QA 报告 + SHA-256 manifest。
- **GPU 独占租约与审批门禁**：Wan 与 `llama.cpp` 共享 GPU 时通过 SQLite WAL 独占租约协调，显存未知即 fail-closed；`prompt_to_video` 路径必须经 Commander 审批准入。
- **多平台 TTS 扩展（B400）**：支持显式配置 IndexTTS-2 MLX（macOS Apple Silicon）或 SoulX-Podcast（Linux CUDA），参考音记录 SHA-256 与授权声明，平台不支持或授权缺失时 fail-closed。详见 [`docs/MUSE_HIGH_VALUE_VIDEO_FACTORY.md`](docs/MUSE_HIGH_VALUE_VIDEO_FACTORY.md) 与 [`docs/MUSE_VIDEO_NARRATION.md`](docs/MUSE_VIDEO_NARRATION.md)。

### 5. 桌面端、本地控制台与 Web Portal
- **正式桌面壳**：根目录 `src-tauri/`（Tauri v2 + Rust + 内置 sidecar 引擎 + 严格 `ipc:` CSP + NSIS 安装器，目标机无需预装 Python）；`desktop/src-tauri/` 保留作开发参考壳（对比见 [`docs/design/TAURI_SHELLS_COMPARISON.md`](docs/design/TAURI_SHELLS_COMPARISON.md)）。
- **本地控制台与 Web Portal**：loopback-only Status API v1（Bearer 认证）驱动任务、DAG、审批、十维意识星图与离线产品库展示；离线产品导出的反馈 JSON 可通过本地 CLI 显式导入并回链至 Research Wiki。

### 6. 安全、审计与自我进化
- **隐私与零意外计费**：私人记忆默认本地处理，未经授权不上云；私有配置 `config/muse.toml`、`config/model-runtime.json` 及本机启动脚本均受 `.gitignore` 保护，同步前可运行 `scripts/pre_github_sync_audit.py` 做零密钥泄露审计。
- **最小权限与失败脱敏**：删除、付款、外发、外部发布均须人工批准；失败诊断仅持久化受限 `exception_type`，不记录原始异常堆栈或敏感路径；第三方插件默认 `execution_enabled=false`。
- **Genesis Evolution X 受控自我进化**：集成只读结构扫描器 `MetaArchitectScanner`（stat-keyed 增量缓存）、`GenesisAutonomousPlanner`（生成 `waiting_approval` 候选工单）、`CapabilityDNARegistry`（能力基因与回滚命令登记）与 `EvolutionLab` 性能回归守护，严格遵守 `PROTECTED_SURFACES` 不可变边界且永不绕过人工审批。

---

## 四、真实产出与验证基线

### 真实样片与工程记录（按证据分层）

| 作品 | 规格 | 状态与证据 |
|---|---|---|
| **《火种不灭：致未知的征服者》** | 45.0s · 1080×1920 · 24 fps · 粤语旁白 + 繁体字幕 | 原创程序化动画短片，QA 全项 PASS（-14.35 LUFS、0 黑帧、全片解码通过），工程/源码/QA 报告见 [`ember-fire/`](ember-fire/README.md) |
| **粤语离线 TTS/ASR + Wan 2.1 硬字幕成片** | 11.68s · 832×480 · 16 fps · 粤语硬字幕 | 2026-12-09 本机实机通关：`canto-tts-nano` 48 kHz + Whisper 词级 `.srt` + Wan 2.1 多镜头自动时长匹配，`CER=0.1304`、`full_decode_ok=true` |
| **PROMETHEUS 品牌宣传片** | 15–30s teaser + 66s 横/竖版 | 15 个已验证 Wan 缓存镜头 + 3s 真实 Dashboard 录屏，ZIP CRC 与路由哈希校验通过；状态 `testing`（待补中文旁白）。见 [`docs/PROJECT_PROMETHEUS.md`](docs/PROJECT_PROMETHEUS.md) |
| **商业视频试产（粤语字幕）** | 24.5s · 9:16 · 1080×1920 · 24 fps | 技术 QA 与 ZIP 完整性通过；复用已有 Wan 镜头，状态 `testing`、未发布、无收入数据。见 [`docs/COMMERCIAL_VIDEO_PILOT_20261114.md`](docs/COMMERCIAL_VIDEO_PILOT_20261114.md) |

*(大体积媒体 `*.mp4`、`*.wav`、`*.zip` 按规范不入库，仅保留源码、分镜、字幕与 QA 报告。)*

### 验证基线与复现口径
- **2026-12-10 Windows 全量回归（`scripts/run_all_checks.py`）**：`py_compile`（126 文件）、Rust `diag_rust_stage`（`fmt + clippy -D warnings + test`）、`ui-prototype` 隔离 `vite build`、`muse_e2e` 均 **PASS**；`pytest` 覆盖 **3,583 用例 + 337 subtests**，初扫 4 项守护失败清零后 5 份关联回归测试 **63/63 PASS**；本地思考引擎与推理可观测性回归 `unittest` **29/29 PASS** + 实机 E2E 通关。
- **历史多环境核验**：Linux x86_64 隔离副本全量回归与 Debian 包验证（B385）、B390 专项测试及事实核验底稿见 [`docs/MUSE_PRODUCT_EVIDENCE_MAP_2026-11-17.md`](docs/MUSE_PRODUCT_EVIDENCE_MAP_2026-11-17.md) 与 [`docs/PROGRESS.md`](docs/PROGRESS.md)。
- **2026-12-10 Genesis Evolution X 连续自进（R1–R25）**：在单 `main` 分支完成 25 轮受控性能与架构进化——CJK 断行 **1.99x**、ASS 卡拉 OK 字幕 **1.60x–1.79x**、自适应切镜 **1.64x**（纯 CPU 综合 **2.01x**）、音频能量窗 **12.69x**、Research Wiki 检索 **1.53x**、`ResearchKnowledgeStore` 批量消除 `N×R×C` & `N+1`（`list_claim_evidence` **2.39x / 481→6 SQL**、`list_source_identity_candidates` **1.55x / 201→2 SQL**）、`AutonomyPlanStore.refresh_execution_status()` 批量同步 **3.02x 写 / 6.27x 稳态**、`MemoryLifecycle`（`causal_timeline` 分层 BFS **4.11x / 170→10 SQL**、`find_by_anchor` **6.08x / 201→1 SQL**、`mirror_to_obsidian` **181→2 SQL**）、`initiative_feedback_bridge` 批量预加载、`TaskQueue.list_tasks()` **2.14x**、`MemoryStore.search()` **2.19x**、`ProgressEventStore` 覆盖索引 **3.13x**、`ImprovementStore.list_proposals()` 消除 `4N+1` 批量查询 **4.76x**、`CapabilityRegistry.find_by_capability()` SQLite 预过滤 **8.59x**、`_dashboard_file_inventory()` 剪枝扫描 **50.05x**、`MetaArchitectScanner` 冷启 **1.72x** / 增量缓存 **1,853x**；8 个核心大模块累计拆分瘦身 **6,492 行**，全仓 343 个模块实现 **零 `>=2,500` 行大文件**并写入永久红线守卫 `tests/test_genesis_perf_regression_guard.py`；R25 全链路 `scripts/muse_smoke.py`（20/20 阶段、92/92 检查、355 回归 0 失败）与 `--mode report --markdown` 25/25 轮全通（详见 [`docs/genesis_x/PROGRESS.md`](docs/genesis_x/PROGRESS.md)）。
- **统计纪律**：代码存在 ≠ 端到端验收；测试夹具/合成测试音 ≠ 真实作品；每项数据均按范围与日期标注，不跨基线混算。

---

## 五、快速开始

### 1. 环境与本地配置
- **核心依赖**：Python 3.11+（核心仅用标准库，`requirements.txt` 仅含 Windows 时区数据 `tzdata`）；可选语音/研究/本地 LLM 依赖见 `requirements-optional.txt`。Node.js 用于前端控制台，Rust + Tauri v2 用于桌面壳。
- **初始化本机配置**：复制 `config\muse.example.toml` 为 `config\muse.toml`（已被 `.gitignore` 保护，切勿提交真实密钥）；可选环境变量参考 `.env.example`（Muse 仅从进程环境变量读取，不自动加载 `.env`）。

### 2. 启动本地 ROCm 思考引擎（可选）
```powershell
# 设置本机 llama.cpp-rocm 与模型路径后启动（默认监听 http://127.0.0.1:8080/v1）
$env:LLAMA_ROCM_DIR = "D:\llama.cpp-rocm"
scripts\start_qwen4_rocm_example.bat
```

### 3. 核心 CLI 与意识主循环
```powershell
$env:PYTHONPATH = "src"

# 1. 核心自检与一键冒烟
py -3.11 -m muse.main --check
py -3.11 scripts\muse_smoke.py            # 离线冒烟 + 重点回归
py -3.11 scripts\run_all_checks.py        # 五步全量聚合检查（py_compile + Rust + pytest + Vite + E2E）
py -3.11 scripts\muse_self_improve.py --mode guard --json   # Genesis Evolution X 性能与结构守护
py -3.11 scripts\muse_self_improve.py --mode report --markdown  # 跨轮次进化证据与实时雷达 Markdown 趋势表

# 2. 意识主循环 muse-mind（自动读取 config/muse.toml 本地模型，加 --no-llm 可纯规则运行）
py -3.11 -m muse.consciousness_loop perceive "请帮我规划一个离线复盘工具"
py -3.11 -m muse.consciousness_loop status
py -3.11 -m muse.consciousness_loop approve <TASK_ID> --by local-user
py -3.11 -m muse.consciousness_loop run --interval 60

# 3. 本地对话、双轨记忆与研究
py -3.11 -m muse.chat_cli "你好，Muse" --thread main
py -3.11 -m muse.memory_cli add "偏好简洁回复" --project profile --source confirmed --kind preference --track user
py -3.11 -m muse.research "local autonomous agent frameworks"
py -3.11 -m muse.research_wiki_audit --limit 5

# 4. 视频合成与本机状态控制台
scripts\muse-video.cmd make "D:\Media\素材" "D:\Media\成片.mp4" --audio "D:\Media\bgm.mp3" --audio-mode music --size 1920x1080
py -3.11 -m muse.status_api --task-db data/tasks/muse.sqlite3 --progress-db data/progress/muse.sqlite3 --port 0
scripts\Muse-Desktop.ps1
```

> **日常 Windows 使用**：运行 `scripts\Install-Muse-Shortcut.ps1` 安装桌面快捷方式，主电脑访问 `http://127.0.0.1:8766/`，停止用 `scripts\Muse-Stop.ps1`。局域网共享仅绑定私有网络地址，**切勿在公共 Wi-Fi 或公网端口转发环境下开启**。
>
> **常见问题**：提示 `No module named muse` 请先设 `$env:PYTHONPATH = 'src'` 或 `pip install -e .`；路径含空格需加双引号；若 `.venv` 启动器损坏报 `No pyvenv.cfg file`，运行 `scripts\Repair-MuseVenv.ps1` 离线诊断与修复。

---

## 六、目录导览

| 路径 | 说明 |
|---|---|
| `src/muse/` | 核心 Python 运行时（525 个模块，分级图谱见 [`docs/SOURCE_TIER_MAP.md`](docs/SOURCE_TIER_MAP.md)）：Commander、TaskQueue、Fascon 原生桥接/内核/溯源、双轨记忆、Research Wiki、`consciousness_loop`、本地模型路由、视频工厂、商业运营引擎与 Status API |
| `native/muse-fascon-core/` | Fascon v1.0.0 统一原生计算与后量子密码学核心（`muse_compute_core.fsc` + `muse_pqc_crypto.fsc` + C11 ABI 垫片，ABI `v10007` · 28 大支柱） |
| `crates/muse-skill-core/` & `crates/muse-native-dsp/` | Rust 核心技能库与原生 DSP 加速库（视频 QA 分类、音频处理确定性原生实现） |
| `immortal-rust-ui/` | 基于 `egui/eframe` 的国风跨平台原生桌面客户端（Win / macOS / Arch / Linux / APK 打包） |
| `src-tauri/` | Tauri v2 + Rust **正式发行桌面壳**（内置 sidecar 引擎与 NSIS 安装器） |
| `ui-prototype/` | 真实 API 驱动的前端控制台与十维意识星图（含 Mind 推理摘要与耗时视图） |
| `web-portal/` | 本机浏览器控制台（状态、灵感、离线产品库、反馈导入） |
| `tests/` | 自动化回归测试套件（3,583+ pytest/unittest 用例） |
| `scripts/` | 冒烟测试、全量检查、ROCm 模型启动模板、桌面构建、预同步审计与视频脚本 |
| `docs/` | 产品宪章、架构文档、CLI 指南、源码分级图谱与历史归档（从 [`docs/INDEX.md`](docs/INDEX.md) 与 [`docs/PROGRESS.md`](docs/PROGRESS.md) 起步） |
| `ember-fire/` | 原创竖屏宣传短片《火种不灭》完整工程与 QA 报告 |
| `config/` | 非敏感配置样例与本地 OpenCode 路由模板（私有配置受 `.gitignore` 保护） |
| `.agents/skills/` | 集成的 DemoLab 项目级 Agent Skills（`deep-research`、`gemini-frontend-design`） |
| `desktop/src-tauri/` | 开发/历史参考桌面壳（发行统一以根目录 `src-tauri/` 为准） |

运行态目录 `data/`、`artifacts/`、`models/`、`vault/`、`.venv/`、`node_modules/`、`target/` 及大体积音视频文件均不纳入版本控制。

---

## 七、原则边界与扩展文档

### 核心工程原则
1. 主动触达必须由明确配置的定时/事件触发器驱动，不假装模型在后台静默运行。
2. 记忆可查看、可导出、可修订；私人资料默认本地保存，不将 Agent 推测写成用户事实。
3. 最小权限原则：删除、覆盖、付款、外发消息、部署与外部发布均须人工显式授权。
4. 未来愿景与当前已验证能力严格分层；测试夹具与概念演示绝不包装为已上线或已变现成果。

### 扩展文档与技能说明
- **运行与协作手册**：[`docs/WEBCODEX_INTERFACE.md`](docs/WEBCODEX_INTERFACE.md) · [`docs/GIT_WORKFLOW.md`](docs/GIT_WORKFLOW.md) · [`docs/MUSE_FEATURE_DELIVERY_DOCTRINE.md`](docs/MUSE_FEATURE_DELIVERY_DOCTRINE.md)
- **品牌与宣传资料**：[`docs/MUSE_BRAND_BROCHURE_PLAN.md`](docs/MUSE_BRAND_BROCHURE_PLAN.md) · [`docs/PROGRESS_BRAND_2026-11-17.md`](docs/PROGRESS_BRAND_2026-11-17.md) · [`docs/MUSE_PRODUCT_EVIDENCE_MAP_2026-11-17.md`](docs/MUSE_PRODUCT_EVIDENCE_MAP_2026-11-17.md)
- **DemoLab Agent Skills**：项目根目录 `.agents/skills/` 集成了 Apache-2.0 协议的 `deep-research` 与 `gemini-frontend-design` 只读指导技能（由 `skills-lock.json` 固定版本，受 Muse Commander 权限约束，不自动授予额外工具权限，详情见 [`RESEARCH.md`](RESEARCH.md) 与 [`NOTES.md`](NOTES.md)）。
