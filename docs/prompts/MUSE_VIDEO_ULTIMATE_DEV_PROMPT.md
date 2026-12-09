# Muse 视频引擎终极进化与高效编程执行提示词（AI 编码代理专用版）

> **使用方法**：将本 Markdown 文件全文（或指定 Phase 章节）直接发送给任意具备代码读写与终端执行能力的 AI 编程助手（如 Claude Code / Codex / Cursor / Antigravity）。文档内已包含**精确到文件路径、函数签名、现有断头路坐标、红线约束与实测验收命令**，AI 无需盲目摸索即可零废话直奔编码。

---

## 📋 给 AI 编程助手的最高系统指令（System Brief）

你现在接手 `d:\AI AGENT\Muse` 的视频子系统升级与架构优化任务。请严格遵守以下**四大工程铁律**，以最高效的开发速度（先打通闭环能用，再逐级提速与拉满质感）完成编码：

1. **架构与安全红线（违反即失败）**
   - **唯一总调度**：所有写操作、任务派发与阶段重跑必须经由 `MuseCommander`（`src/muse/muse_commander.py` + `TaskQueue`），**严禁**新建后台线程池队列、第二套调度器或绕过 `require_commander_ticket`。
   - **零未授权依赖与单主干纪律**：**严禁**运行 `pip install` / `npm install`、严禁联网下载模型权重、严禁克隆或混入 GPL/AGPL 第三方代码；保持 Git 在 `main` 分支，不留长期侧分支。
   - **资源感知与优雅降级（Graceful Fallback）**：LM Studio / ComfyUI / Wan 2.1 / CosyVoice / AMD AMF 硬件编码任一未就绪时，**必须 100% 无感自动降级**到纯本地确定性路径（模板脚本 / Piper·CantoTTS / PIL 高清图板 / CPU `libx264`），绝不允许阻断一键出片闭环。
   - **产品哈希校验兼容**：对 `product_dir` 或 `product.zip` 的任何改动，**必须**确保 `VideoProductBuilder.verify_path(products_root, initiative_id, version_id)` 100% 校验通过（注意其对 `manifest.json["files"]` 与 ZIP 成员集合的严格白名单断言）。

2. **本机测试与验证环境（直接复用，勿猜路径）**
   - Pytest 解释器：`D:\venvs\muse_dev\Scripts\python.exe`（运行前设置 `$env:PYTHONPATH="d:\AI AGENT\Muse\src"`）。
   - 前端构建校验：在 `ui-prototype/` 下执行 `npm run build`。
   - Windows 子进程无弹窗规范：所有新增 `subprocess.run` / `Popen` 调用必须附带 `**no_console_window_kwargs()`（来自 `muse.process_utils`）。

3. **开发节奏要求**
   - 按下方 **P0（断头路秒通，立竿见影）→ P1（核心新能力补齐）→ P2（巨型文件解耦与极致性能优化）** 顺序推进。
   - **每完成一个子任务，立即运行对应 pytest 验证**，绿灯后再进入下一个，拒绝一次性改几千行最后全盘报错。

---

## 🔍 Muse 视频系统现状全景诊断（39 个模块深度审计结论）

经过全仓源码级排查，Muse 视频底座已完成 6 步 Commander DAG、Rust 时间轴桥接、非线性缓动运镜、3-Way 调色、实时侧链闪避混音、全帧解码 QA 与剪映/OTIO 导出，但仍存在以下 **三大类核心缺口**：

### 一、 亟待完善的「半成品 / 断头路」（代码已写好 80%，但最后一公里未接线！）
1. **三级 SHA-256 磁盘缓存已写完却完全没接进主流程**：
   - `src/muse/video_scene_cache.py`（350 行）已完整实现了线程安全、带 LRU 淘汰与哈希校验的 `ContentHashVideoCache`（支持 `tts_segments`、`scene_clips`、`audio_mix` 三级缓存），但全仓搜索发现 **`one_click_video.py` 根本没有 import 和调用它**！每次改一个标点或调色都要全量重算所有 TTS 和未变分镜。
2. **后端高阶能力在前端 `StudioView.svelte` 与 HTTP API 中被隐藏**：
   - `commander_api.py` 的 `video-produce` 路由与 `one_click_video.py` 已支持 `template_id`（生产模板）、`camera_easing`（缓动曲线）、`transition_seconds`（转场时长）、`bgm_path`（自定义 BGM）及自定义 `scenes` 分镜数组，但 `ui-prototype/src/lib/StudioView.svelte` 的「一键极速出片」面板**没有暴露模板选择器、镜头缓动、BGM 选择和分镜预编辑能力**。
   - `package_product` 已在 `product_dir/nle_interchange/` 下生成了剪映专业版草稿（`jianying_draft/`）、达芬奇 `timeline.otio` 和卡拉 OK `subtitles.ass`，但 HTTP API 没有单独下载 NLE 工程包的端点，前端也没有「导出剪映草稿 / OTIO」按钮，且 `product.zip` 因 `VideoProductBuilder.verify_path` 白名单限制尚未把 `nle_interchange/*` 纳入 ZIP 归档。
3. **一键出片与「成果库审片闭环」差最后一步绑定**：
   - `one_click_video.py` 的 `package_product` 直接写盘并调 `VideoProductBuilder.verify_path`，**没有像 `VideoProductBuilder._record_creator_artifact` 那样自动关联写入 `InitiativeStore`（`data/initiatives/muse.sqlite3`）并生成视觉联系表（`video_contact_sheet.py`）**。导致一键出片产出的作品在成果库列表里点「人工视觉审片」提示“没有可核验的联系表”，点「创作审片反馈」提示“尚未绑定 Creator Initiative”。
4. **同步阻塞 HTTP 请求体验短板**：
   - `POST /api/v1/commander/video-produce` 目前在 HTTP 请求线程内同步 `drain_plan` 等待全部 6 步跑完（纯 CPU 约 8~15s，若开 Wan 2.1 AI 镜头可达数分钟），期间前端只能显示静态文字，看不到当前跑到第几步（规划/配音/第几幕渲染/质检）。

### 二、 还需要开发的核心新功能（从“能用”迈向“顶级创作生产力”）
1. **本地大模型动态脚本导演（LLM Script Director + 硬规则确定性兜底）**：
   - 目前 `one_click_video.py` 的 `build_default_scenes()`（L329-L388）无论输入什么选题，都只是把 `topic` 字符串填空进固定的 3 段死板模板话术（“今日同大家拆解一个关键主题…”）。
   - **需开发**：当本机 LM Studio / 本地 OpenAI 兼容端点在线时，自动根据选题、受众、平台调性生成真正有钩子（黄金前 3 秒 Hook）、有干货拆解、有金句收尾的 3~6 幕结构化分镜 JSON（含每幕旁白、英文视觉 Prompt、推荐运镜与重点高亮词）；本地模型未加载或超时（>8s）时，瞬间无感回退到 `video_production_templates.py` 确定性模板。
2. **「黄金 3 秒 AI 动态镜头 + 干货信息图板」智能混合路由（Hybrid Shot Routing）**：
   - 目前 `shot_source` 只能全局一刀切选 `pil`、`comfyui` 或 `wan21`。全片用 `wan21` 耗时极长，全片用 `pil` 开头缺乏视觉冲击。
   - **需开发**：新增 `shot_source="hybrid_hook"` 模式——第 1 幕（Hook）自动调用 `wan21`/`comfyui` 生成吸睛动态视觉，中间干货幕用升级版高颜值 PIL 信息卡片（并行秒出），既抓眼球又把总耗时控制在极低水平。
3. **升级版 PIL 电影级动态版式系统 + 16:9 横屏智能封面帧生成（Cover / Thumbnail）**：
   - 目前 `_render_scene_plate`（L422-L497）只有单一布局，且当开启 `burn_ass_subtitles=True` 时，PIL 卡片上的大段旁白文字会与底部 ASS 卡拉 OK 字幕视觉重叠！
   - **需开发**：① 当 `burn_ass_subtitles=True` 时，PIL 图板自动切换为「纯净视觉海报模式（大标题 + 核心金句关键词徽章 + 底部留空安全区给 ASS 动态字幕）」；② 自动提取/渲染首帧高对比度封面图 `cover.png`，供抖音/B站发布直接使用。
4. **CosyVoice 本地高表现力音色适配器接入 + 一键局部单幕重绘 UI 按钮**：
   - 仓库内已存在 `tts-engines/CosyVoice` 与 `tts-engines/cosy-venv`，可在 `synthesize_narration` 增加可选的本地隔离进程适配器（未就绪自动降级 CantoTTS / Piper）；并在前端成果详情中暴露 `rework_video_stage_via_commander` 单幕重绘 / 仅重混音频按钮。

### 三、 代码架构与性能亟需优化的技术债（Tech Debt & Performance）
1. **两个超巨型上帝文件（God Files）急需模块化拆分**：
   - `src/muse/one_click_video.py` 已膨胀至 **4,682 行（210 KB）**，混杂了粤语/国语 TTS 探测、PIL 绘图、ComfyUI/Wan2.1 工作流构建与历史校验、HMAC/scrypt 人工审片口令加密、Commander 6 步 Handler、QA 失败分类与局部返工。
   - `src/muse/video_product_builder.py` 已膨胀至 **3,530 行（226.5 KB）**。
   - **优化方案**：保持 `muse.one_click_video` 原有全部公开函数导出签名 100% 向后兼容（re-export），将内部逻辑拆分为清晰的单一职责子模块（详见下方 P2 任务单）。
2. **编码器硬件加速未在 `one_click_video.py` 生效**：
   - `video_factory.py` 已实现了经真机验证的 AMD `h264_amf` 硬件编码选择与 `GpuLeaseSession` 租约保护，但 `one_click_video.py` 里的分镜渲染、xfade 合成、ASS 烧录硬编码写死了 `-c:v libx264`（L2663, L2697, L2738, L2767）。
3. **重复 FFmpeg 子进程与冗余转码开销**：
   - 目前 `compose_video` 先把每幕编码成 H.264 MP4 → `xfade` 解码再重编码一次 H.264 → 若开 ASS 字幕又解码重编码第三次 H.264（三代有损转码 + 3 倍耗时）！
   - **极致优化**：将 `ass='...'` 滤镜直接合并进 `build_xfade_filter_complex` 的最终输出 `[vout]` 节点之后，**一次合成直出，砍掉整整一轮全片解码+重编码耗时，同时消除二次压缩画质损失**！
   - 同理，`package_product` 阶段将 `final.mp4` 整片读入内存 `video_dst.write_bytes(Path(...).read_bytes())`（L2900），大视频会造成内存峰值翻倍，应改为流式 `shutil.copyfile` + 分块哈希。

---

## 🚀 分阶段高效编程任务单（AI 请按顺序逐项实施并验收）

### ⚡ Phase 1（P0 · 最高 ROI）：接通现有断头路，立即实现「2~5 倍提速 + 完整闭环」

#### Task 1.1：将 `ContentHashVideoCache` 正式接入 `one_click_video.py` 三大热点阶段
- **目标文件**：`src/muse/one_click_video.py`、`src/muse/video_scene_cache.py`
- **具体实现**：
  1. 在 `build_one_click_video_handlers` 中初始化 `cache = ContentHashVideoCache(data_dir / "cache" / "one_click_video", enabled=enable_cache)`（默认 `enable_cache: bool = True`）。
  2. **`synthesize_narration` 缓存**：仅当 `narration_synthesizer is None`（使用真实本地 CantoTTS / Piper，避免干扰单元测试里的自定义 mock 函数计数！）时，用 `build_narration_cache_key` 查缓存；命中则直接恢复 `narration.wav` 与段落元数据，未命中则在合成后 `cache.put("tts_segments", ...)`。
  3. **`compose_video` 分镜缓存**：对每个 `pil` 图板分镜，用 `build_scene_clip_cache_key` 计算哈希（包含分辨率、fps、`dur`、`cam_move`、`camera_easing`、`scene_grade`、`burn_ass_subtitles`、标题与旁白文本）；命中则跳过 PIL 绘制与 FFmpeg `zoompan` 编码，直接恢复 `plate_XX.png` 与 `scene_XX.mp4`。
  4. **`compose_video` 混音缓存**：用 `build_audio_mix_cache_key` 缓存 `mixed_audio.m4a`；并在 `compose_video.json` 状态中记录 `"cache_stats": {"tts_hit": bool, "scene_hits": int, "audio_mix_hit": bool}`。
- **注意边界**：当测试传入自定义 `narration_synthesizer`、`comfyui_shot_renderer` 或 `wan21_video_renderer` 回调时，跳过对应层缓存以确保测试钩子调用次数断言（如 `test_video_selective_rework.py` 中的 `assertEqual(synth_calls, 1)`）100% 兼容！

#### Task 1.2：合并 `xfade` 与 `ASS` 滤镜链，消除第三次冗余全片重编码 + 流式文件拷贝
- **目标文件**：`src/muse/one_click_video.py`、`src/muse/video_compose_quality.py`
- **具体实现**：
  1. 在 `compose_video` 中，若需要烧录 ASS 字幕且 `ass_file.is_file()`，优先尝试直接在 `xfade` 的 `-filter_complex` 末尾追加 `,ass='<escaped_path>'` 一次编码直出 `video_only.mp4`；仅当单次滤镜失败时才回退到原有的无字幕 `video_only.mp4`（满足零崩溃降级）。
  2. 将 `package_product` 中的 `video_dst.write_bytes(Path(...).read_bytes())` 替换为 `shutil.copyfile`，避免大视频内存暴涨。

#### Task 1.3：打通一键出片产物的「视觉联系表 + Creator Initiative 账本 + NLE 压缩包归档」
- **目标文件**：`src/muse/one_click_video.py`、`src/muse/video_product_builder.py`、`src/muse/commander_api.py`
- **具体实现**：
  1. 在 `package_product` 中调用 `muse.video_contact_sheet`（或轻量 FFmpeg 抽帧拼接）生成联系表，以及首帧高清封面 `nle_interchange/cover.png`。
  2. 在 `VideoProductBuilder.verify_path`（`src/muse/video_product_builder.py` L3413-L3470）的 `allowed_members` 校验中，允许可选的 `nle_interchange/subtitles.ass`、`nle_interchange/timeline.otio`、`nle_interchange/jianying_draft/draft_content.json`、`nle_interchange/jianying_draft/draft_meta_info.json` 存在于 `product.zip`（当 `manifest.get("nle_interchange")` 声明了精确文件名与 SHA-256 时严格核验其哈希，保持 fail-closed 安全标准），从而让用户下载一个 `product.zip` 就拿到全部剪映和达芬奇可编辑工程！
  3. 在 `package_product` 末尾可选关联 `InitiativeStore`（写入 `creator_initiative_id`），使前端成果库的「审片反馈」与「创作时间线」对一键出片作品开箱即用。

#### Task 1.4：补齐前端 `StudioView.svelte` 高阶控制项与实时阶段反馈
- **目标文件**：`ui-prototype/src/lib/StudioView.svelte`、`ui-prototype/src/lib/api.ts`、`src/muse/commander_api.py`
- **具体实现**：
  1. 在 `StudioView.svelte` 的 `#one-click-video-panel` 增加折叠式「高级导演参数」：
     - **脚本模板（`template_id`）**：下拉选择默认通用 / 知识拆解 / 产品展示 / 故事短片（对齐 `VIDEO_PRODUCTION_TEMPLATES`）。
     - **镜头缓动物理曲线（`camera_easing`）**：`ease_in_out_cubic`（电影平滑阻尼）、`ease_out_expo`（快切戏剧急停）、`linear`。
     - **转场时长（`transition_seconds`）**：0.2s ~ 0.8s 滑块。
  2. 当 `oneClickBurnAss` 开启时，后端 `_render_scene_plate` 自动切换为「纯净海报视觉布局」（放大视觉主题与核心金句卡片，底部 22% 留空给 ASS 动态卡拉 OK 字幕，彻底解决双字幕重叠）。

---

### 🎬 Phase 2（P1 · 质感质变）：动态 AI 编剧导演 + 黄金 3 秒混合镜头路由

#### Task 2.1：实现本地 LLM 动态脚本导演（带硬超时与确定性模板双保险）
- **新建文件**：`src/muse/video_script_director.py`（控制在 300 行以内，高内聚纯模块）
- **核心契约**：
  - 函数：`plan_dynamic_scenes(topic: str, *, platform: str, language: str, template_id: str | None = None, scene_count: int = 4, endpoint: str = "http://127.0.0.1:1234/v1", timeout_seconds: float = 8.0) -> tuple[list[dict[str, Any]], dict[str, Any]]`
  - 行为：
    1. 先用极快探测（`0.5s` loopback HTTP）检查本地 LM Studio 是否有 **已加载（loaded）** 的聊天模型（复用 `muse.gpu_resources` 的探测准则，绝不触发未加载大模型的阻塞加载）。
    2. 若模型已就绪，使用严格的 JSON Schema Prompt 生成 `3~6` 幕短视频高留存脚本：
       - 第 1 幕必须是 **反常识/痛点黄金 3 秒 Hook**；
       - 中间幕为 **结构化递进拆解**（每幕带 `highlight_keywords: list[str]` 供图板高亮）；
       - 末幕为 **价值收束行动召唤**；
       - 同时为每幕输出匹配的英文 `visual_prompt`、推荐 `camera_move` 与主题 `accent_hex`。
    3. 严格校验返回 JSON 的字段类型、字数上下限、语言（`zh-HK` 粤语口语词校验 / `zh-CN` 现代书面口语校验）；任何超时、格式异常或模型离线，**0 报错无缝降级**到 `build_default_scenes()`，并在 `plan_script.json` 的 `director_provenance` 字段诚实记录 `"source": "local_llm" | "deterministic_template_fallback"`。

#### Task 2.2：实现 `shot_source="hybrid_hook"` 黄金 3 秒混合算力路由
- **目标文件**：`src/muse/one_click_video.py`、`src/muse/commander_api.py`、`ui-prototype/src/lib/StudioView.svelte`
- **具体实现**：
  - 将 `SHOT_SOURCES` 扩展为 `("pil", "comfyui", "wan21", "hybrid_hook", "auto")`。
  - 当选择 `hybrid_hook` 时：第 1 幕优先尝试 `wan21`（若不可用尝试 `comfyui`，再不可用降级 `pil`），第 `2..N` 幕全部走并行缓存 `pil` 高清动态图板。用 1 个镜头的 GPU 预算换取整条片子开篇 300% 的视觉留存率！

---

### 🏗️ Phase 3（P2 · 架构减重）：拆分 4,600+ 行上帝文件与解锁硬件编码

#### Task 3.1：无损解耦 `one_click_video.py`（保持 100% 导出兼容）
- **重构目标**：将 `src/muse/one_click_video.py`（4,682 行）拆分为以下职责清晰的子模块，并在 `one_click_video.py` 顶部通过显式 `from muse.xxx import ...` 保持所有历史测试与外部调用 **零修改兼容**：
  1. `src/muse/video_tts_local.py`：封装本地 CantoTTS 与国语 Piper 路径解析、分段合成、静音拼接与粤语韵律对齐。
  2. `src/muse/video_comfy_wan_bridge.py`：封装 ComfyUI `:8188` 探测、`build_wan21_workflow`、`validate_wan21_workflow`、`verify_wan21_execution_record` 及自启动守护。
  3. `src/muse/video_plate_renderer.py`：封装 `_render_scene_plate`（支持标准卡片模式、ASS 留白海报模式、关键词高亮徽章与 `cover.png` 封面渲染）。
  4. `src/muse/video_review_crypto.py`：封装 `HUMAN_REVIEW_*`、`scrypt` + `HMAC-SHA256` 审片口令派生、校验与 `build_human_review_package`。
  5. `src/muse/one_click_video.py`（瘦身至 ~900 行以内）：纯粹保留 Commander 6 步 DAG 编排入口、QA 失败分类与局部返工协调。

#### Task 3.2：接入已验证的硬件编码器（`h264_amf` / `libx264` 自适应选择）
- **目标文件**：`src/muse/one_click_video.py`
- **具体实现**：复用 `muse.video_capabilities.probe_ffmpeg_encoders` 的缓存探测结果（进程级缓存，避免每次出片重复跑 smoke test），当宿主 AMD `h264_amf` 可用且通过 `GpuLeaseSession` 租约检查时支持可选硬件编码加速；否则稳定使用 `libx264 -preset veryfast -crf 20`。

---

## ✅ 强制验收清单（Definition of Done）

AI 在宣称任何阶段开发完成前，**必须在终端实测并贴出以下全部绿灯输出**：

```powershell
# 1. 核心超融合、缓存、合成质量、局部返工与可编辑导出回归测试（必须 0 failed）
$env:PYTHONPATH="d:\AI AGENT\Muse\src"
D:\venvs\muse_dev\Scripts\python.exe -m pytest `
  tests/test_video_hyperfusion_top20.py `
  tests/test_video_compose_quality.py `
  tests/test_video_selective_rework.py `
  tests/test_single_shot_rework.py `
  tests/test_video_editable_export.py `
  tests/test_video_factory_dashboard_e2e.py `
  tests/test_video_upstream_fusion.py `
  tests/test_video_upstream_manifest.py -v

# 2. 缓存提速实测基准（同一选题连续跑 2 次 run_one_click_video_via_commander，验证第 2 次耗时下降 >= 50% 且输出 MP4 均通过 QA 与 VideoProductBuilder.verify_path）

# 3. 若修改了 ui-prototype，必须通过前端类型与打包构建校验
Push-Location "d:\AI AGENT\Muse\ui-prototype"
npm run build
Pop-Location
```

### 交付汇报格式要求
1. **已完成任务与修改文件清单**（精确到新增/修改的函数与行数变化）。
2. **实测性能与质量证据**（贴出真实 `pytest` 通过数、首次冷启动成片耗时 vs 缓存命中热启动成片耗时、输出 MP4 的 LUFS 响度与 `verify_path` 结果）。
3. **零破坏确认**（确认未引入新第三方依赖、未破坏 `MuseCommander` 唯一调度边界、Git 仍在 `main` 单主干）。
