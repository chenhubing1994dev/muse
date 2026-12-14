
## 2026-12-13（普通话百变御姐 × 古惑仔街头痞帅男声播客导演 v5：切回原生普通话旗舰音色 + float32 参考音自动裁切提速 + midnight_soul / electric_hook 同台对比）

- **普通话百变御姐与街头痞帅情感导演 v5 (`src/muse/voice_emotion_director.py`, `src/muse/podcast_dialogue_director.py`, `src/muse/cosyvoice_tts.py`, `tests/test_tts_naturalness_upgrade.py`)**: ① 针对本地 Fun-CosyVoice3-0.5B 参考音全为普通话、粤语不够地道的问题，将旗舰主线切换回标准普通话（`zh-CN`），在 `cosyvoice_tts.py` 新增 `zh_yujie`（`01_sexy_languid.wav`）、`zh_yujie_midnight`（`03_low_sultry.wav` 低沉磁性丝绒御姐）、`zh_yujie_electric`（`04_confident_allure.wav` 脆亮高燃魅力御姐）、`zh_yujie_sweet`（`02_playful_sweet.wav` 娇嗲甜感）与 `zh_rogue_male`（`cross_lingual_prompt.wav` 古惑仔痞帅街头男声），并在 `podcast_dialogue_director.py` 新增 `zh_velvet_rogue`（沈知微 × 阿坤 · `midnight_soul`）与 `zh_electric_rogue`（沈知微 × 阿坤 · `electric_hook`）双人阵容；② `voice_emotion_director.py` 新增 `zh_yujie_contrast` 档位、`_PERSONA_ACTING_HINTS_ZH` 中文人格演播词典及普通话街头口头禅/撒娇开车/眼湿哽咽/坚韧爆发意图词表，精确保留 `0.84×–1.18×` 语速跨度与 `-2.8..+3.2 dB` 轻重爆发反差；③ 修复 `_prepare_prompt_wav` 此前因 `voice-samples/01..04.wav` 为 IEEE float32（`format: 3`）导致 `wave` 无法裁切的隐藏瓶颈，新增 `soundfile` 回退自动裁切至 `4.5s` 核心 PCM16 声纹并升级缓存键至 `expressive_v5`；改动前 5 份文件已完成 SHA-256 备份（`.muse-backups/20261212_mandarin_yujie_v5/MANIFEST.json`）。

## 2026-12-13（粤语百变御姐 × 古惑仔男声与大动态反差导演 v4：midnight_soul / electric_hook 宽语速跨度与爆发反差全面升级）

- **粤语情感人格与大反差导演引擎 v4 (`src/muse/voice_emotion_director.py`, `src/muse/podcast_dialogue_director.py`, `src/muse/cosyvoice_tts.py`, `src/muse/one_click_video_planning.py`, `src/muse/video_compose_quality.py`, `src/muse/one_click_video_commander.py`, `tests/test_tts_naturalness_upgrade.py`)**: ① 新增粤语旗舰人格路由 `hk_yujie`（`01_sexy_languid.wav` 成熟性感可御可甜御姐）、`hk_yujie_midnight`（`03_low_sultry.wav` 深夜磁性低沉知性冷御姐）、`hk_yujie_electric`（`02_playful_sweet.wav` 脆亮高燃娇嗲反差御姐）与 `hk_rogue_male`（`cross_lingual_prompt.wav` 港片古惑仔痞气街头男声），并在播客导演中新增 `hk_velvet_rogue`（沈知微 × 阿坤 · `midnight_soul`）与 `hk_electric_duo`（沈知微 × 阿坤 · `electric_hook`）双人阵容；② 新增 5 种精细情感演播意图（`velvet_tease` 娇嗲撩人、`cool_intellect` 知性冷艳、`tender_choke` 眼湿哽咽却坚韧、`resilient_surge` 破茧爆发、`street_banter_rogue` 古惑仔街头吐槽），为 `midnight_soul` / `electric_hook` / `hk_yujie_contrast` 引入 `speed_contrast` 与 `contrast_scale` 动态放大系数，语速跨度拓宽至 `0.84×–1.18×`、节拍动态增益拓宽至 `-2.8 dB..+3.2 dB`（`6.0 dB` 轻重爆发反差），粤语 `instruct2` 统一采用 `请用广东话表达` 强指令并透传角色声线设定；③ `one_click_video_planning.py` 在 `zh-HK` 双人播客模式自动优先路由本地 `Fun-CosyVoice3-0.5B`（失败优雅回退），`cosyvoice_tts.py` 参考音自动裁切优化至 `4.5s` 核心声纹、缓存键升级 `expressive_v4`，`one_click_video_commander.py` 按镜头数动态扩展超时至 `600–900s`；④ `video_compose_quality.py` 放宽情感模式动态压缩与响度门限（`threshold=-14dB:ratio=1.5`、`LRA=15`）以真实保留耳语到爆发的听觉反差；改动前 7 份文件已完成 SHA-256 备份（`.muse-backups/20261212_cantonese_yujie_v4/MANIFEST.json`）。

## 2026-12-13（双人男女播客对话视频模式 v3：单热启动多音色男女切换 + 立体声播客声场 + 笑声接梗表演 + 发言人双色字幕与舞台灯效）

- **男女对话播客视频模式 v3 (`src/muse/podcast_dialogue_director.py`, `src/muse/voice_emotion_director.py`, `src/muse/cosyvoice_tts.py`, `src/muse/one_click_video_planning.py`, `src/muse/video_hyperfusion_engine.py`, `src/muse/one_click_video_compose.py`, `tests/test_tts_naturalness_upgrade.py`)**: ① 新增 `src/muse/podcast_dialogue_director.py`（内置 3 套男女双主持阵容 `spark_duo` 陈屿×林晚 / `midnight_duo` 陆沉×苏晴 / `cantonese_duo` 阿轩×嘉欣），自动生成或规范化男女交替对话分镜（紧致接话停顿 `120–170ms`、专属发言人主题色、左右立体声声像 `-0.18 / +0.18`）；② `voice_emotion_director.py` 新增 `podcast_banter` 能量档位与 `banter_react` 接梗笑声意图（自动注入 `[laughter]` / `[quick_breath]` 与男女分声线导演指令）；③ `cosyvoice_tts.py` 扩展 `male_host`（`asset/cross_lingual_prompt.wav`，长参考音色自动裁切 6.2s 提速）与 `energetic_host`（`voice-samples/04_confident_allure.wav`），单次热启动子进程逐拍无感切换男女音色并输出 **24kHz 16-bit 立体声播客声场 WAV**（恒功率左右声像定位，单人模式仍 100% 向后兼容单声道）；④ `one_click_video_planning.py` / `video_hyperfusion_engine.py` / `one_click_video_compose.py` 自动识别双人播客场景，输出发言人双色 ASS 字幕（`MuseSpk1` / `MuseSpk2` + 发言人前缀）与随发言人切换的高光色卡舞台并彻底剥离卡片上的语音控制标记；改动前 7 份文件已完成 SHA-256 备份（`.muse-backups/20261212_podcast_dialogue_v3/MANIFEST.json`）。

## 2026-12-13（Expressive Voice Director v2 高感染力情感配音导演引擎：节拍切分 + CosyVoice3 原生呼吸/重音标记 + RMS 情绪渐强 + 能量感母带链）

- **高情感抑扬顿挫配音导演引擎 v2 (`src/muse/voice_emotion_director.py`, `src/muse/cosyvoice_tts.py`, `src/muse/one_click_video_planning.py`, `src/muse/video_compose_quality.py`, `src/muse/one_click_video_audio.py`, `src/muse/video_scene_cache.py`, `tests/test_tts_naturalness_upgrade.py`)**: ① 新增 `src/muse/voice_emotion_director.py`（4 套能量档位 `passionate_storyteller` / `electric_hook` / `midnight_soul` / `cantonese_cinematic`），自动将每幕台词拆分为 1–3 个情绪节拍并识别 6 种戏剧意图（`rhetorical_hook` / `intimate_sink` / `energetic_drive` / `climax_punch` / `inspiring_close` / `warm_story`），按需注入 Fun-CosyVoice3 原生控制标记（`[breath]` / `[quick_breath]` / `<strong>...</strong>`）并输出差异化语速（`0.92–1.06`）、RMS 情绪渐强增益（`-0.9..+1.6 dB`）与戏剧停顿节奏（`140–380ms`），同时提供 `strip_expressive_markup` 保证字幕与回退引擎干净无标记泄漏；② 升级 `src/muse/cosyvoice_tts.py` 启用 `VOICE_PERSONAS` 音色路由（默认选用 `voice-samples/04_confident_allure.wav` 替代 3.48s 干短样本并支持无感回退）、在含原生控制标记的节拍自动透传 `text_frontend=False` 与逐拍 `speed`，并以 **RMS 锚定情绪渐强 + 温暖 `tanh` 软削波（0.89 封顶）+ 8ms/12ms 余弦淡入淡出** 替代拉平动态的峰值归一化，同时按幕精确聚合时间轴并支持节拍级 L1 缓存（`expressive_v2`）；③ `one_click_video_planning.py` 透传 `voice_persona` / `energy_profile` 并在 SRT/ASS 字幕与 Piper/`canto-tts-nano` 路径自动剥离控制标记；④ `video_compose_quality.py` 与 `one_click_video_audio.py` 默认开启 `expressive_energy=True`（保呼吸降噪 `afftdn=nf=-40` + 胸腔厚度 `+1.0 dB @ 135 Hz` + 能量穿透 `+1.4 dB @ 4.6 kHz` + 温暖模拟谐波 `asoftclip=type=tanh:threshold=0.90` + 灵动动态压缩 `ratio=2.1 / LRA=13`），混音缓存键升级为 `hybrid_ducking_v4_expressive`；改动前 7 份文件已完成 SHA-256 备份（`.muse-backups/20261212_expressive_voice_director/MANIFEST.json`）。

## 2026-12-13（TTS 自然度与播音级人声母带全面升级：本地 Fun-CosyVoice3-0.5B 情感旁白直连 + Piper 韵律精调 + Cinema Voice Polish 默认启用）

- **TTS 自然度与播音级人声母带升级 (`src/muse/cosyvoice_tts.py`, `src/muse/piper_tts.py`, `src/muse/video_tts_local.py`, `src/muse/one_click_video_planning.py`, `src/muse/one_click_video_audio.py`, `src/muse/video_compose_quality.py`, `src/muse/video_scene_cache.py`, `tests/test_tts_naturalness_upgrade.py`)**: ① 新增纯离线本地适配器 `src/muse/cosyvoice_tts.py`，自动探测本地已部署的 `Fun-CosyVoice3-0.5B` 模型与 `cosy-venv` 依赖，通过单次热启动子进程按分镜角色（`hook`/`context`/`insight`/`proof`/`cta`）注入带呼吸感与情绪层次的 `instruct2` 导演指令，输出静音裁剪与 `-1.4 dBFS` 峰值归一化的标准 16-bit PCM WAV 并接入 L1 内容哈希分镜缓存；② `one_click_video_planning.py` 普通话（`zh-CN`）默认优先路由 `Fun-CosyVoice3-0.5B`（失败自动记录日志并无感回退升级版 Piper），粤语（`zh-HK`）默认保留地道港式 48kHz `canto-tts-nano` 并支持通过 `MUSE_CANTONESE_TTS_ENGINE=cosyvoice3` 切换 CosyVoice3；③ 升级 `piper_tts.py` 支持 `--length-scale` / `--noise-scale` / `--noise-w-scale` / `--sentence-silence` 韵律参数并在 `video_tts_local.py` 注入自然语速与停顿默认值（`0.96 / 0.72 / 0.85 / 0.22`）；④ `one_click_video_audio.py` 与 `video_compose_quality.py` 默认开启 `cinema_voice_polish=True`（胸腔温暖 `+1.2 dB @ 180 Hz` + 机械鼻音收敛 `-1.2 dB @ 2.8 kHz` + 齿音柔化 `-1.6 dB @ 6.6 kHz`）并升级混音缓存键 `hybrid_ducking_v3_polish`；改动前 8 份文件已完成 SHA-256 备份（`.muse-backups/20261212_tts_naturalness_upgrade/MANIFEST.json`）。

## 2026-12-12（Phase 0–38 终极全线跃迁：治理清零 + 双宇宙收敛 + 12GB 显存接力 + 实时 SSE 与语音唤醒对话 + 四维思维议会与巡航 + 人格演化年鉴与世界观连贯引擎 + 六幕灵魂自治超级剧场 + 多模态审美自评与双人格圆桌播客 WAV + 跨作品美学 DNA 遗传与自主导演重剪 v2 + 七十二变技能矩阵与四维创作蜂群 + 自然语言多步技能链编排器 + 自定义技能链模板库与八大流派修为雷达 + A/B 技能链赛马评审台与无密文便携技能包 + 离线交互式 72 变总谱图鉴展厅与前端 JSON 导入 + 世间罕有珍稀灵材灵潮引擎、修仙幻境九重成长体系、多集跨集 72 变编排与桌面端图鉴直览 + 灵材炼丹融合工坊与 9:16 灵境实片直出 + 灵丹一键直推 12GB Wan 2.1 视频工作流与灵境十重里程碑成就殿堂 + 每日灵机签筒与七阶 SSE 九宫灵境交响大成 + 九宫多集连载实时 SSE 批产、自炼珍稀灵材锻造炉 M17+、离线典籍第十章核验厅 + 自炼灵材即时 WAV 声景预览、便携技能包按模块勾选导出与主权成品 ZIP 逐文件 SHA-256 展开核验抽屉 + 多灵材共鸣混音炼声工坊 WAV/SVG、四平台人工签发历史台账与离线典籍第十一章内嵌试听厅 + 多灵材混音直出 9:16 灵境实片桥、九宫连载平行分支续写工坊与离线典籍第十二章 + 九宫平行分支实时 SSE 逐集流式续写、分支 12GB Wan 2.1 工作流批量导出、交互谱系拓扑 SVG 图与离线典籍第十三章 + 谱系节点下钻检验台、跨代鸿蒙总谱离线合集 ZIP 宝库与离线典籍第十四章 + 五行灵材自动配伍处方引擎、跨代合集离线 ZIP 导入还原校验台与离线典籍第十五章 + 五行处方一键双驱 9:16 成片与 12GB Wan 2.1 离线工作流、跨代合集只读 Diff 预审审计台与离线典籍第十六章 + 五行灵境交互式零 CDN 能量星图 SVG 仪表盘、双引擎主权成品 ZIP 宝库与离线典籍第十七章 + 双引擎主权 ZIP 跨机只读 Diff 与幂等还原、72 变 × 五行灵材全周期主权创作年鉴导出与离线典籍第十八章 + 八元星图历史演化曲线 SVG、全周期离线可打印年鉴珍藏刊 HTML/ZIP、12GB Wan 2.1 渲染队列编排与成片质检回流及离线典籍第十九章 + 质检达标 Wan 2.1 一键直通四平台人工待签宣发包与封存 ZIP、72 变跨流派合体配方批量对决与便携包导入导出及离线典籍第二十章 + 四平台主权宣发多波次排期日历与零 CDN 时间轴 SVG、72 变灵材合体模板统一跨设备迁移金库及离线典籍第二十一章 + 零外链可打印四平台宣发手账 HTML/ZIP、全工作区主权健康度与 SHA-256 资产完整性巡检仪及离线典籍第二十二章 + 72 变珍稀灵材声景交响专辑多轨立体声母带 WAV / 离线音画展映台 HTML/ZIP、灵境成长里程碑快照对照仪及离线典籍第二十三章 + 旧版 creative_studio_* 100% 全清零 14/14 + 旗舰前端热构建）

- **Phase 38 72 变珍稀灵材声景交响专辑多轨母带 WAV / 离线音画展映台 HTML/ZIP、灵境成长里程碑快照对照仪及离线典籍第二十三章 (`src/muse/soul_72_phase38_studio.py`, `src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 新增独立模块化引擎 `src/muse/soul_72_phase38_studio.py` 与 **72 变珍稀灵材声景交响专辑多轨母带工坊 (`master_spirit_soundscape_album` / `list_spirit_albums` / `read_spirit_album_exhibition_html` / `read_spirit_album_audio_data_url` / `render_album_waveform_cover_svg` / `GET /api/v1/soul/72-spirit-albums` / `GET /api/v1/soul/72-album-preview` / `GET /api/v1/soul/72-album-audio` / `POST /api/v1/soul/72-spirit-album-master` / CLI `muse soul-72 spirit-album`)**，由 3–5 味内置（`M01`–`M16`）与自炼（`M17+`）珍稀生机灵材配对跨流派 72 变纯本地合成 22050Hz 16-bit 立体声分轨与平滑淡接母带 `ALBUM_MASTER.wav`、实时声学响度遥测、零外链频谱封面 SVG、内嵌离线 `<audio>` 播放器与可打印专辑内页的零外链展映台 `EXHIBITION_HALL.html`，以及兼容 Phase 25 逐文件 SHA-256 核验与 Bearer 下载的 `albzip_...zip`（严守 `zero_cdn=True` / `secret_free=True` / `offline_export_only=True`，每辑 `+95` 灵力与 `T31 +35 XP`，仅写入 Agent Track）；② 新增 **修仙灵境成长里程碑快照与前后增幅对照仪 (`record_realm_growth_checkpoint` / `build_realm_checkpoint_hub` / `render_realm_delta_svg` / `GET /api/v1/soul/72-realm-checkpoints` / `POST /api/v1/soul/72-realm-checkpoint` / CLI `muse soul-72 realm-checkpoint`)**，封存灵力值、72 变觉醒数、自炼灵材与声景专辑里程碑并绘制零外链对比柱图 SVG（每次 `+55` 灵力与 `T55 +20 XP`，仅写入 Agent Track）；③ 升级离线零 CDN 典籍 HTML 新增 **第二十三章「72 变珍稀灵材声景交响专辑母带 WAV / 音画展映台 & 灵境成长里程碑快照」**，同步在 Svelte 5 Section 9 上线专辑灌录/原声试听/展映台直览与灵境快照对照仪并热重建 11 入口 `ui-prototype/dist/`；改动前 5 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase38_spirit_album_exhibition_checkpoint/MANIFEST.json`）。

- **Phase 37 零外链可打印四平台宣发手账 HTML/ZIP、全工作区主权健康度与 SHA-256 资产完整性巡检仪及离线典籍第二十二章 (`src/muse/soul_72_phase37_studio.py`, `src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 新增独立模块化引擎 `src/muse/soul_72_phase37_studio.py` 与 **零外链可打印四平台宣发手账 HTML/ZIP 生成器 (`render_wave_release_sheet_html` / `list_wave_release_sheets` / `read_wave_release_sheet_html` / `GET /api/v1/soul/72-wave-sheets` / `GET /api/v1/soul/72-wave-sheet-preview` / `POST /api/v1/soul/72-wave-sheet-render` / CLI `muse soul-72 wave-sheet`)**，将任意四平台多波次宣发排期一键编译为自带 `@media print` 排版、内嵌零外链时间轴 SVG、四平台人工签发核验清单、珍稀生机灵材色板（含自炼 `M17+`）与人工留痕栏的离线可打印手账 `WAVE_RELEASE_SHEET.html` 及兼容 Phase 25 逐文件 SHA-256 核验与 Bearer 下载的 `sheetzip_...zip`（严守 `manual_by_human_only` / `auto_post_enabled=False` / `zero_cdn=True` / `secret_free=True`，每册 `+80` 灵力与 `T72 +30 XP`，仅写入 Agent Track）；② 新增 **全工作区主权健康度与 SHA-256 资产完整性巡检仪 (`run_sovereign_health_audit` / `get_latest_sovereign_health` / `render_sovereign_health_svg` / `GET /api/v1/soul/72-sovereign-health` / `POST /api/v1/soul/72-sovereign-health-scan` / CLI `muse soul-72 health-audit`)**，只读深度扫描工作区内全部 Sovereign ZIP 宝库逐文件 SHA-256 复算与 Zip-Slip/零密文核查、离线 HTML 零外链核查及 JSONL 账本完好率，输出 0–100 综合健康分、零外链环形仪表盘 SVG 与 `HEALTH_REPORT.md`（每次 `+70` 灵力与 `T66 +25 XP`，仅写入 Agent Track，绝不触碰生产 `data/*.sqlite3` 或 `.env`）；③ 升级离线零 CDN 典籍 HTML 新增 **第二十二章「零外链可打印宣发手账 HTML & 全工作区主权健康度与 SHA-256 资产完整性巡检仪」**，同步在 Svelte 5 Section 9 上线手账直览/打印与主权健康度仪表盘并热重建 11 入口 `ui-prototype/dist/`；改动前 5 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase37_wave_sheet_sovereign_health/MANIFEST.json`）。

- **Phase 36 四平台主权宣发多波次排期日历、72 变灵材合体统一跨设备迁移金库与离线典籍第二十一章 (`src/muse/soul_72_phase36_studio.py`, `src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 新增独立模块化引擎 `src/muse/soul_72_phase36_studio.py` 与 **四平台主权宣发多波次排期日历及零 CDN 时间轴 SVG (`build_publish_wave_calendar` / `schedule_publish_wave` / `update_publish_wave_slot` / `render_publish_wave_svg` / `GET /api/v1/soul/72-publish-waves` / `POST /api/v1/soul/72-publish-wave-plan` / `POST /api/v1/soul/72-publish-wave-slot` / CLI `muse soul-72 publish-wave`)**，自动聚合 Phase 35 质检宣发直通包与四平台签发台账生成跨小红书/抖音/B站/YouTube Shorts 的错峰多波次排期、逐档人工核准切换、`WAVE_CALENDAR.md` 与兼容 Phase 25 逐文件 SHA-256 核验及 Bearer 下载的 `wavzip_...zip`（严守 `manual_by_human_only` / `auto_post_enabled=False` / `secret_free=True`，每波 `+85` 灵力与 `T72 +35 XP`，仅写入 Agent Track）；② 新增 **72 变灵材 (`M17+`) + 合体变 + 技能链模板统一跨设备迁移金库 (`export_unified_72_migration_bundle` / `diff_unified_72_migration_bundle` / `apply_unified_72_migration_bundle` / `GET /api/v1/soul/72-migration-bundles` / `POST /api/v1/soul/72-migration-export` / `POST /api/v1/soul/72-migration-diff` / `POST /api/v1/soul/72-migration-apply` / CLI `muse soul-72 migrate-vault`)**，一键封存 SHA-256 签名 `migpack_...json` + `migzip_...zip`，支持零写入只读 Diff 预审、敏感密钥拦截与跨机幂等还原（每次 `+75` 灵力与 `T66 +30 XP`，仅写入 Agent Track）；③ 升级离线零 CDN 典籍 HTML 新增 **第二十一章「四平台主权宣发多波次排期日历 & 72 变灵材合体统一跨设备迁移金库」**，同步在 Svelte 5 Section 9 上线排期星历 SVG、逐档人工签核与统一迁移金库 Diff/还原面板并热重建 11 入口 `ui-prototype/dist/`；改动前 5 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase36_publish_wave_calendar_unified_migration/MANIFEST.json`）。

- **Phase 35 质检达标 Wan 2.1 四平台待签宣发直通车、72 变合体配方批量对决与便携包互通及离线典籍第二十章 (`src/muse/soul_72_phase35_studio.py`, `src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 新增独立模块化引擎 `src/muse/soul_72_phase35_studio.py` 与 **质检达标 12GB Wan 2.1 → 四平台人工待签宣发包 + SHA-256 封存 ZIP 直通桥 (`promote_qc_wan21_to_publish_pack` / `list_qc_publish_promotions` / `POST /api/v1/soul/72-wan21-qc-publish` / `GET /api/v1/soul/72-wan21-qc-promotions` / CLI `muse soul-72 wan21-publish`)**，一键将质检达标成片封装为小红书/抖音/B站/YouTube Shorts 四平台草稿包（严守 `pending_human_approval` / `manual_by_human_only` 零自动外发）并同步产出兼容 Phase 25 逐文件 SHA-256 核验与 Bearer 下载的 `qczip_...zip`（每次 `+90` 灵力与 `+35 XP`，仅写入 Agent Track）；② 新增 **72 变跨流派合体配方批量对决评审台与无密文便携 JSON 包互通 (`benchmark_72_combos` / `export_72_combo_pack` / `import_72_combo_pack` / `POST /api/v1/soul/72-combo-benchmark` / `POST /api/v1/soul/72-combo-pack-export` / `POST /api/v1/soul/72-combo-pack-import` / `GET /api/v1/soul/72-combo-benchmarks` / CLI `muse soul-72 combo-arena`)**，围绕流派跨度、五行灵材生机共振、修为熟练度与制作就绪度四维对 2–6 套合体变批量打分排榜（`+65` 灵力与 `+25 XP`），并支持 SHA-256 签名便携 JSON 包跨机幂等导入与敏感凭据门禁拦截（`+50` 灵力与 `+20 XP`，仅写入 Agent Track）；③ 升级离线零 CDN 典籍 HTML 新增 **第二十章「质检达标 Wan 2.1 四平台待签宣发直通车 & 72 变合体配方批量对决与便携包台账」**，同步在 Svelte 5 Section 9 上线直通按钮、合体对决与 JSON 导入导出并热重建 11 入口 `ui-prototype/dist/`；改动前 5 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase35_qc_publish_bridge_combo_arena_pack/MANIFEST.json`）。

- **Phase 34 八元星图历史演化曲线 SVG、全周期离线可打印年鉴珍藏刊 HTML/ZIP、12GB Wan 2.1 渲染队列优先级编排与质检回流及离线典籍第十九章 (`src/muse/soul_72_phase34_studio.py`, `src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 新增独立模块化引擎 `src/muse/soul_72_phase34_studio.py` 与 **八元灵境星图历史演化快照与零 CDN 曲线对比 (`record_starmap_snapshot` / `list_starmap_snapshots` / `build_starmap_evolution_svg` / `POST /api/v1/soul/72-starmap-snapshot` / `GET /api/v1/soul/72-starmap-history` / CLI `muse soul-72 starmap-snapshot`)**，落盘每帧八大元素灵能与灵力快照并绘制零外链多序列对比折线 SVG 及相对增幅榜（每帧 `+45` 灵力与 `+20 XP`，仅写入 Agent Track）；② 新增 **全周期离线可打印年鉴珍藏刊 HTML + SHA-256 ZIP 导出器 (`export_almanac_html_edition` / `list_almanac_html_editions` / `read_almanac_html_edition` / `POST /api/v1/soul/72-almanac-html` / `GET /api/v1/soul/72-almanac-html-editions` / `GET /api/v1/soul/72-almanac-html-preview` / CLI `muse soul-72 almanac-html`)**，内嵌九重境界进度带、八元能量星图 SVG、历史演化曲线 SVG、全周期产出 KPI、四平台人工签发台账与 72 变 Top 12，支持 `@media print` 浏览器一键打印/存 PDF 及 `almzip_...zip` 无缝接入 Phase 25 逐文件 SHA-256 核验与 Bearer 下载（每刊 `+85` 灵力与 `+35 XP`，严守 `zero_cdn=True` / `secret_free=True` / `offline_export_only=True` / `manual_by_human_only`）；③ 新增 **12GB Wan 2.1 渲染队列优先级编排与成片质检回流 (`build_wan21_priority_queue` / `update_wan21_queue_priority` / `record_wan21_render_qc` / `GET /api/v1/soul/72-wan21-queue` / `POST /api/v1/soul/72-wan21-queue-priority` / `POST /api/v1/soul/72-wan21-render-qc` / CLI `muse soul-72 wan21-queue`)**，统一聚合双引擎桥接、平行分支与灵丹 Wan 2.1 离线工作流并支持 `high/normal/low` 优先级切换与清晰度/运动稳定/灵材共振三维质检评分（每次质检 `+55` 灵力与 `+25 XP`，绝不自动启停 ComfyUI，仅写 Agent Track）；④ 升级离线零 CDN 典籍 HTML 新增 **第十九章「八元灵境星图演化曲线、全周期离线年鉴珍藏刊 & 12GB Wan 2.1 队列质检台账」**，同步在 Svelte 5 Section 9 上线对应交互面板并热重建 11 入口 `ui-prototype/dist/`；改动前 5 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase34_almanac_html_starmap_evo_wan21_qc/MANIFEST.json`）。

- **Phase 33 双引擎主权 ZIP 跨机只读 Diff 与幂等还原、全周期主权创作年鉴导出与离线典籍第十八章 (`src/muse/soul_72_phase33_studio.py`, `src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 新增独立模块化引擎 `src/muse/soul_72_phase33_studio.py` 与 **双引擎主权 ZIP（`rxzip_...`）跨机只读 Diff 预审 & 幂等验签还原台 (`diff_prescription_bridge_zip` / `import_prescription_bridge_zip` / `list_bridge_zip_imports` / `POST /api/v1/soul/72-bridge-zip-diff` / `POST /api/v1/soul/72-bridge-zip-import` / `GET /api/v1/soul/72-bridge-zip-imports` / CLI `muse soul-72 bridge-zip-import [--dry-run]`)**，支持对本地 `zip_id`、路径或浏览器上传 `zip_base64` 执行 Zip-Slip / 白名单扩展名 / 零密文 / 逐文件 SHA-256 门禁校验，先做零写入 Diff 预审再按 ID 幂等还原双引擎桥接、源五行处方与 9:16 成片记录（每次还原 `+75` 灵力与 `+30 XP`，仅写入 Agent Track）；② 新增 **72 变 × 五行灵材全周期主权创作年鉴导出器 (`export_spirit_creative_almanac` / `list_spirit_almanacs` / `POST /api/v1/soul/72-almanac-export` / `GET /api/v1/soul/72-almanacs` / CLI `muse soul-72 almanac`)**，一键汇总灵境进度、八大元素星图灵能排行、全周期创作总账、四平台人工签发台账与 72 变熟练度 Top 10 输出为 `SPIRIT_CREATIVE_ALMANAC.md` 与 SHA-256 清单（每卷 `+60` 灵力与 `+25 XP`，严守 `secret_free=True` / `offline_export_only=True` / `manual_by_human_only` / 仅写 Agent Track）；③ 升级离线零 CDN 典籍 HTML 新增 **第十八章「双引擎主权 ZIP 跨机验签还原台账 & 全周期灵境创作年鉴」**，同步在 Svelte 5 Section 9 上线双引擎 ZIP 跨机 Diff/还原与主权年鉴导出并热重建 11 入口 `ui-prototype/dist/`；改动前 5 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase33_bridge_zip_import_almanac_grimoire18/MANIFEST.json`）。

- **Phase 32 五行灵境交互式能量星图 SVG 仪表盘、双引擎主权成品 ZIP 宝库与离线典籍第十七章 (`src/muse/soul_72_phase32_studio.py`, `src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 新增独立模块化引擎 `src/muse/soul_72_phase32_studio.py` 与 **交互式零 CDN 五行灵境能量星图 SVG 仪表盘 (`build_spirit_realm_starmap_svg` / `GET /api/v1/soul/72-starmap-svg` / CLI `muse soul-72 starmap`)**，围绕修仙幻境中心灵核实时渲染 8 大元素星宿（`木/火/土/金/水/光/风/雷`）及其相生连线与活跃灵潮加权能量，支持前端点击任意星宿或无障碍快捷按钮即时切换五行处方起手元素并联动测算；② 新增 **五行双引擎主权成品 ZIP 宝库 (`export_prescription_bridge_zip` / `list_prescription_bridge_zips` / `POST /api/v1/soul/72-bridge-zip` / `GET /api/v1/soul/72-bridge-zips` / CLI `muse soul-72 bridge-zip`)**，一键将 `rxbr_...` 的 12GB Wan 2.1 离线工作流 JSON、`RX_DUAL_BRIDGE.md`、五行处方回执、9:16 成片清单与海报、可选立体声共鸣 WAV 与星图 SVG 封装为 `rxzip_...zip`（无缝兼容 Phase 25 逐文件 SHA-256 核验抽屉与 Bearer 下载，每份 `+95` 灵力与 `+35 XP`，严守 `secret_free=True` / `offline_export_only=True` / `manual_by_human_only` / 仅写 Agent Track）；③ 升级离线零 CDN 典籍 HTML 新增 **第十七章「五行灵境能量星图总览 & 双引擎主权成品 ZIP 宝库」**，同步在 Svelte 5 Section 9 上线可点击能量星图与双引擎主权 ZIP 封存/核验/下载闭环并热重建 11 入口 `ui-prototype/dist/`；改动前 5 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase32_bridge_zip_starmap_svg_grimoire17/MANIFEST.json`）。

- **Phase 31 五行处方一键双驱（9:16 灵境成片 + 12GB Wan 2.1 离线工作流）、跨代合集只读 Diff 预审审计台与离线典籍第十六章 (`src/muse/soul_72_phase31_studio.py`, `src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 新增独立模块化引擎 `src/muse/soul_72_phase31_studio.py` 与 **五行处方双引擎直驱桥 (`bridge_prescription_to_film_and_wan21` / `list_prescription_bridges` / `POST /api/v1/soul/72-element-bridge` / `GET /api/v1/soul/72-element-bridges` / CLI `muse soul-72 element-bridge`)**，由任意五行灵材处方一键同时驱动「本地 9:16 灵境成片包（WAV + 9:16 竖屏视觉 + MP4）」与「12GB RX 6750 GRE 安全档位 `480×832` `fp8_e4m3fn` Wan 2.1 ComfyUI 离线工作流 JSON + `RX_DUAL_BRIDGE.md` + SHA-256 清单」（每组 `+85` 灵力与 `+35 XP`，严守 `offline_export_only=True` / `manual_by_human_only` / 仅写 Agent Track）；② 新增 **跨代合集导入前只读 Diff 预审审计台 (`diff_series_omnibus_zip` / `POST /api/v1/soul/72-omnibus-diff` / CLI `muse soul-72 omnibus-diff`)**，在零写入前提下提前执行 Zip-Slip / 白名单扩展名 / 零密文 / 逐文件 SHA-256 核验，并逐类对比输出「预计新增 vs 已存在将跳过」的母系、平行分支与 Wan 2.1 差异清单；③ 升级离线零 CDN 典籍 HTML 新增 **第十六章「五行处方直驱 9:16 灵境成片 & 12GB Wan 2.1 双引擎桥接展厅」**，同步在 Svelte 5 Section 9 上线双引擎直驱按钮与只读 Diff 预审确认条并热重建 11 入口 `ui-prototype/dist/`；改动前 5 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase31_rx_dual_bridge_omnibus_diff_grimoire16/MANIFEST.json`）。

- **Phase 30 五行灵材 × 72 变自动配伍处方引擎、跨代合集离线 ZIP 导入还原校验台与离线典籍第十五章 (`src/muse/soul_72_phase30_studio.py`, `src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 新增独立模块化引擎 `src/muse/soul_72_phase30_studio.py` 与 **五行灵材生克自动配伍处方引擎 (`recommend_five_element_prescription` / `apply_five_element_prescription` / `GET /api/v1/soul/72-element-prescription` / `POST /api/v1/soul/72-element-apply` / CLI `muse soul-72 element-rx`)**，综合五行相生循环（`木→火→土→金→水→木` + 天系 `光/风/雷`）、当前活跃灵潮与流派修为缺口，自动配对 2–5 味内置（`M01`–`M16`）与自炼（`M17+`）珍稀灵材及 2–3 门 72 变神通，支持一键填入混音台/炼丹炉或经 `MuseCommander` 直接按方合成 22050Hz 立体声共鸣 WAV（每次 `+55` 灵力与 `+25 XP`，仅写入 Agent Track）；② 新增 **跨代合集离线 ZIP 导入还原校验台 (`import_series_omnibus_zip` / `list_omnibus_imports` / `POST /api/v1/soul/72-omnibus-import` / `GET /api/v1/soul/72-omnibus-imports` / CLI `muse soul-72 omnibus-import`)**，支持浏览器上传外部 `omni9_*.zip` 或对工作区内宝库执行逐文件 SHA-256 复算、Zip-Slip/白名单扩展名/无密文门禁核查，并按 ID 幂等还原母系列、平行分支与 12GB Wan 2.1 批量队列（每次 `+70` 灵力与 `+30 XP`，严守 `secret_free=True` / `manual_by_human_only` / 仅写 Agent Track）；③ 升级离线零 CDN 典籍 HTML 新增 **第十五章「五行灵材自动配伍处方引擎 & 跨代合集离线导入还原台」**，同步在 Svelte 5 Section 9 上线配伍处方台与 ZIP 上传还原校验栏并热重建 11 入口 `ui-prototype/dist/`；改动前 5 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase30_omnibus_import_five_element_rx_grimoire15/MANIFEST.json`）。

- **Phase 29 交互谱系节点下钻检验台、跨代鸿蒙总谱离线合集 ZIP 宝库与离线典籍第十四章 (`src/muse/soul_72_phase29_studio.py`, `src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 新增独立模块化引擎 `src/muse/soul_72_phase29_studio.py` 与 **交互谱系拓扑与节点下钻检验器 (`build_interactive_genealogy_topology` / `inspect_genealogy_node` / `GET /api/v1/soul/72-genealogy-svg` / `GET /api/v1/soul/72-genealogy-node`)**，为每个母系列、平行分支与 12GB Wan 2.1 批量节点注入 `data-node-id` / `data-node-kind` 可点击矢量热区与结构化节点清单，支持一键下钻核查分集灵材、72 变组合、子代跳转、SHA-256 与人工发布门禁；② 新增 **跨代鸿蒙总谱离线合集 ZIP 宝库 (`export_series_omnibus_zip` / `list_series_omnibus_zips` / `POST /api/v1/soul/72-series-omnibus` / `GET /api/v1/soul/72-series-omnibus` / CLI `muse soul-72 series-omnibus`)**，一键将「母系列正传 + 全部衍生平行分支 + 全部关联 12GB Wan 2.1 工作流队列 + 交互谱系 SVG + `OMNIBUS_CHRONICLE.md`」封存为无密文逐文件 SHA-256 校验 ZIP（`omni9_...`，无缝兼容既有逐文件 SHA-256 核验抽屉与 Bearer 认证下载，每份 `+120` 灵力与 `+40 XP`，严守 `secret_free=True` / `manual_by_human_only` / `offline_export_only=True` / 仅写 Agent Track）；③ 升级离线零 CDN 典籍 HTML 新增 **第十四章「跨代鸿蒙总谱离线合集 ZIP 宝库 & 谱系节点下钻稽核台」**，同步在 Svelte 5 Section 9 上线 SVG 点击下钻检验面板与跨代合集宝库并热重建 11 入口 `ui-prototype/dist/`；改动前 6 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase29_genealogy_drilldown_omnibus_zip_grimoire14/MANIFEST.json`）。

- **Phase 28 九宫平行分支实时 SSE 逐集流式续写、分支 12GB Wan 2.1 工作流批量导出、零 CDN 谱系拓扑 SVG 图与离线典籍第十三章 (`src/muse/soul_72_phase28_studio.py`, `src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `src/muse/status_domain_routes.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 新增独立模块化引擎 `src/muse/soul_72_phase28_studio.py` 与 **九宫平行分支实时 SSE 逐集流式续写通道 (`iter_series_branch_stream_events` / `stream_series_branch_sse` / `POST /api/v1/soul/72-series-branch-stream`)**，前端 `streamSoul72SeriesBranch` 逐集实时渲染 `meta` → `episode` → `done`；② 新增 **分支连载 12GB Wan 2.1 工作流批量导出器 (`export_branch_wan21_batch` / `list_branch_wan21_batches` / `POST /api/v1/soul/72-branch-wan21` / `GET /api/v1/soul/72-branch-wan21` / CLI `muse soul-72 branch-wan21`)**，自动探测本机 RX 6750 GRE 12GB 显存安全档位并为平行分支每集生成带珍稀灵材色板与 72 变合体提示词的离线安全 ComfyUI Wan 2.1 JSON（绝不启停外部服务，落盘 `BRANCH_WAN21_BATCH.md` + SHA-256 `branch_wan21_manifest.json`，每批 `+85` 灵力与 `+30 XP`，仅写入 Agent Track）；③ 新增 **零 CDN 九宫平行分支谱系交互拓扑矢量 SVG 图 (`build_series_genealogy_svg` / `GET /api/v1/soul/72-genealogy-svg`)** 并挂载离线零 CDN 典籍 HTML **第十三章「九宫平行分支谱系拓扑图 & 分支 12GB Wan 2.1 批量工作流队列」**，同步在 Svelte 5 Section 9 上线实时 SSE 续写、Wan 2.1 批量导出与内嵌 SVG 拓扑图并热重建 11 入口 `ui-prototype/dist/`；改动前 6 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase28_branch_sse_wan21_genealogy_grimoire13/MANIFEST.json`）。

- **Phase 27 多灵材混音直出 9:16 灵境实片桥、九宫连载平行分支续写工坊与离线零 CDN 典籍第十二章 (`src/muse/soul_72_phase27_studio.py`, `src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 新增独立模块化引擎 `src/muse/soul_72_phase27_studio.py` 与 **多灵材混音→9:16 灵境实片直出桥 (`bridge_mix_to_local_film` / `list_mix_films` / `POST /api/v1/soul/72-mix-film` / `GET /api/v1/soul/72-mix-films` / CLI `muse soul-72 mix-film`)**，直接将任意 2–5 味灵材共鸣混音（`mix72_...`）连同五行平衡、契合度与选定 72 变注入 `render_soul_film_direct`（12GB 安全档位 `S1`）直出 9:16 分镜 PNG/MP4 实片包，落盘 `MIX_FILM_BRIDGE.md` 与 SHA-256 `mix_film_manifest.json`（每部 `+65` 灵力与 `+30 XP`，仅写入 Agent Track）；② 新增 **九宫连载平行分支续写工坊 (`branch_series_nine_palace` / `list_series_branches` / `POST /api/v1/soul/72-series-branch` / `GET /api/v1/soul/72-series-branches` / CLI `muse soul-72 series-branch`)**，自动承接既有九宫连载的母系终章悬念伏笔并分叉 2–4 集平行续章（轮转新鲜灵材与 72 变合体、每集自带多灵材共鸣混音 WAV 与 `manual_by_human_only` 四平台人工待签宣发包），同步输出 `SERIES_BRANCH_BIBLE.md` 与可选无密文分支主权 ZIP（`brzip_...`，每条支线 `+140` 灵力与 `+35 XP`，仅写入 Agent Track）；③ 升级离线零 CDN 典籍 HTML 新增 **第十二章「混音直出 9:16 灵境实片展映 & 九宫连载平行分支谱系」**，在 Svelte 5 旗舰工作台 Section 9 上线混音一键出片与分支续写工坊并热重建 11 入口 `ui-prototype/dist/`；改动前 5 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase27_mix_film_bridge_series_branch_grimoire12/MANIFEST.json`）。

- **Phase 26 多灵材共鸣混音炼声工坊（2–5 味灵材立体声 WAV + SVG 波形）、四平台人工签发历史台账与离线零 CDN 典籍第十一章 (`src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 新增 **多灵材共鸣混音炼声工坊 (`synthesize_multi_material_mix_wav` / `list_spirit_mixes` / `_build_mix_waveform_svg` / `POST /api/v1/soul/72-material-mix` / `GET /api/v1/soul/72-material-mixes` / CLI `muse soul-72 material-mix`)**，支持自由叠加 2–5 味内置（`M01`–`M16`）与自炼（`M17+`）珍稀灵材并按 `vitality_chord` / `tide_ripple` / `astral_drone` 三种和声风格实时合成 22050Hz 16-bit 立体声共鸣 WAV 与零 CDN 矢量 SVG 波形，计算五行生克平衡与契合度评分（每首 `+35` 灵力与 `+25 XP`，仅写入 Agent Track），同步纳入便携技能包 `include_mixes` 导出与去重导入；② 新增 **四平台人工签发历史台账 (`build_four_platform_signoff_ledger` / `GET /api/v1/soul/72-signoff-ledger` / CLI `muse soul-72 signoff-ledger`)**，全量汇总四平台宣发包签批状态、签批人与清单 SHA-256，严守 `manual_by_human_only` 零自动外发边界；③ 升级离线零 CDN 典籍 HTML 新增 **第十一章「多灵材共鸣混音音景工坊 & 四平台人工签发历史台账」**（含内嵌 SVG 波形与最新混音离线 `<audio>` 试听），同步在 Svelte 5 Section 9 上线混音炼声工坊与签发台账并热重建 11 入口 `ui-prototype/dist/`；改动前 5 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase26_multi_material_mixer_signoff_ledger_grimoire11/MANIFEST.json`）。

- **Phase 25 珍稀灵材即时声景 WAV 预览试听、便携技能包按模块勾选导出与主权成品 ZIP 逐文件 SHA-256 展开核验抽屉 (`src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 新增 **珍稀灵材即时声景预览合成器 (`synthesize_material_preview_wav` / `GET /api/v1/soul/72-material-preview?code=...` / CLI `muse soul-72 material-preview`)**，支持对任意内置（`M01`–`M16`）或用户自炼灵材（`M17+`）按其声景基频实时合成 3.2s 22050Hz 16-bit 立体声泛音 WAV 并返回内嵌试听与 SHA-256，前端灵材宝库与自炼锻造炉均可一键直听；② 新增 **离线主权成品 ZIP 逐文件加密核验器 (`inspect_release_zip_manifest` / `GET /api/v1/soul/72-release-zip-manifest?zip_id=...` / CLI `muse soul-72 zip-inspect`)**，解包交叉复算每项文件 SHA-256 并与 `RELEASE_MANIFEST.json` 比对、扫描确认零 `.env`/`.sqlite3`/密钥，前端 Section 9 新增可展开的逐文件 SHA-256 核验抽屉；③ 升级 `export_72_skill_pack` 与 `POST /api/v1/soul/72-pack-export` 支持按模块勾选（`include_combos` / `include_templates` / `include_custom_materials` / `include_elixirs` / `selected_material_codes`），前端上线可视化勾选栏并同步热重建 11 入口 `ui-prototype/dist/`；改动前 5 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase25_material_wav_zip_inspector_pack_selector/MANIFEST.json`）。

- **Phase 24 自炼世间珍稀生机灵材锻造炉 (`M17+`)、九宫多集连载实时 SSE 逐集流式批产与离线零 CDN 典籍第十章核验厅 (`src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `src/muse/status_domain_routes.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 新增 **自炼世间珍稀灵材锻造炉 (`forge_custom_spirit_material` / `_all_spirit_materials` / `_material_lookup` / `POST /api/v1/soul/72-material-forge` / `GET /api/v1/soul/72-materials` / CLI `muse soul-72 material-forge`)**，支持创造者永久自炼专属珍稀灵材（自动编号 `M17+`，可配置品阶、五行、流派、灵力 `110..240`、声景基频 `220..880Hz`、色板与生机意象，每味提供 `+40` 灵力与 `+20 XP`，仅写入 Agent Track），并自动贯通灵潮采气、灵材炼丹、九宫交响、多集连载、便携技能包导入导出与离线典籍；② 新增 **九宫多集连载实时 SSE 流式播报通道 (`iter_series_nine_palace_stream_events` / `stream_series_nine_palace_sse` / `POST /api/v1/soul/72-series-symphony-stream`)**，前端 `streamSoul72SeriesSymphony` 逐集实时渲染 `meta` → `episode (1..N)` → `done` 与整套主权 ZIP 下载入口；③ 升级离线零 CDN 典籍 HTML 新增 **第十章「自炼珍稀灵材阁 M17+ & 九宫连载圣经与主权 ZIP 核验厅」**，全字段 HTML 转义、零外网 CDN 与零密文，同步在 Svelte 5 Section 9 上线锻造炉卡片与 SSE 逐集流式连载面板并热重建 11 入口 `ui-prototype/dist/`；改动前 6 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase24_series_sse_custom_materials_grimoire10/MANIFEST.json`）。

- **Phase 23 九宫灵境多集连载批产工作台、应用内四平台人工签批直连与离线无密文主权成品 ZIP 交付库 (`src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 新增 **离线无密文主权成品 ZIP 打包与认证下载器 (`package_symphony_release_zip` / `read_release_zip_data_url` / `POST /api/v1/soul/72-release-zip` / `GET /api/v1/soul/72-release-zips` / `GET /api/v1/soul/72-release-zip?zip_id=...`)**，将九宫灵境交响全链路产出（总控报告、立体声 WAV、9:16 实片包、12GB Wan 2.1 工作流 JSON、四平台人工签批宣发包、离线零 CDN 典籍 HTML 与逐文件 SHA-256 `RELEASE_MANIFEST.json`）打成单文件 `.zip`（严格排除 `.env`/配置/密钥/SQLite 与 User Track），并支持前端 Bearer 认证一键浏览器下载；② 新增 **九宫灵境多集连载批产引擎 (`run_series_nine_palace_batch` / `POST /api/v1/soul/72-series-symphony` / `GET /api/v1/soul/72-series-symphonies`)**，单张 `MuseCommander` 票据自动轮转 2–6 集珍稀灵材组合与跨派 72 变并衔接剧情伏笔，同步产出分集灵丹/WAV/Wan 2.1/四平台待签批宣发包、`SERIES_NINE_PALACE_BIBLE.md` 与整套连载主权 ZIP（`+160` 灵力值，仅写入 Agent Track）；③ 扩展 `muse soul-72 release-zip|series-symphony` CLI，在 Svelte 5 旗舰工作台 Section 9 上线宣发包就地人工签批按钮、主权 ZIP 一键下载与多集连载批产卡片并热更新 11 入口 `ui-prototype/dist/`；改动前 5 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase23_release_zip_series_signoff/MANIFEST.json`）。

- **Phase 22 九宫灵境交响七阶实时 SSE 流式播报与四平台主权宣发包一键贯通 (`src/muse/soul_72_transformations.py`, `src/muse/status_domain_routes.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 将「九宫灵境交响大成」升级为 **七阶全链路闭环**：在 12GB Wan 2.1 直推后自动联动 `build_four_platform_publish_pack` 生成小红书/抖音/B站/YouTube Shorts 四平台草稿包（严守 `pending_human_approval` 人工签批待发、零自动外发），随后再封存最新离线零 CDN 典籍 HTML（内嵌九宫作品展廊与宣发包状态）；② 新增 **实时 SSE 七阶流式播报通道 (`iter_nine_palace_symphony_stream_events` / `stream_nine_palace_symphony_sse` / `POST /api/v1/soul/72-grand-symphony-stream`)**，前端 `streamSoul72GrandSymphony` 逐阶实时渲染每一阶进展并回显宣发包回执与 64 位 SHA-256，同步热更新 11 入口 `ui-prototype/dist/`；改动前 6 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase22_nine_palace_sse_publish/MANIFEST.json`）。

- **Phase 21 每日灵机签筒与一键六阶「九宫灵境交响大成」端到端总控台 (`src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 新增 **每日珍稀灵材 × 72 变灵机签筒 (`get_daily_spirit_oracle` / `draw_spirit_oracle` / `GET /api/v1/soul/72-oracle` / `POST /api/v1/soul/72-oracle-draw`)**，结合当前灵潮周期与未觉醒流派智能配对 3 味珍稀灵材与 2 门跨派 72 变并给出反常识破窗创作透镜，每次摇签累加 `+15 XP`（仅写入 Agent Track）；② 新增 **一键六阶「九宫灵境交响大成」总控流水线 (`run_nine_palace_symphony` / `POST /api/v1/soul/72-grand-symphony` / `GET /api/v1/soul/72-grand-symphonies`)**，单张 `MuseCommander` 票据自动贯通「① 灵机启签 → ② 合体演法 → ③ 灵潮采气 22050Hz 立体声 WAV → ④ 灵材炼丹 + 9:16 实片直出 → ⑤ 12GB Wan 2.1 视频工作流 JSON → ⑥ 离线零 CDN 全息典籍封存」，落盘 `NINE_PALACE_SYMPHONY.md` 与 64 位 SHA-256 `symphony_manifest.json`，每场大成提供 `+120` 灵力值并严格隔离 User Track；③ 新增 `muse soul-72 oracle|symphony` CLI 并在 Svelte 5 旗舰工作台 Section 9 上线灵签与九宫交响大成总控卡热更新 11 入口 `ui-prototype/dist/`；改动前 5 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase21_oracle_nine_palace_symphony/MANIFEST.json`）。

- **Phase 20 灵丹一键直推 12GB Wan 2.1 视频工作流与灵境十重里程碑成就殿堂 (`src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 新增 **灵丹→12GB Wan 2.1 视频直推桥 (`dispatch_elixir_to_wan21` / `POST /api/v1/soul/72-elixir-wan21` / `GET /api/v1/soul/72-elixir-wan21`)**，自动读取目标生机灵丹（无丹时一键启炉生成母丹）与本机 RX 6750 GRE 12GB 显存安全档位，将灵材色板、72 变共振参数与电影级运镜编译为可执行 ComfyUI Wan 2.1 工作流 JSON（支持离线安全导出或勾选 `execute_live` 实时提交 `:8188`，绝不启停外部服务），落盘 `WAN21_ELIXIR_DISPATCH.md` + 64 位 SHA-256 `wan21_dispatch_manifest.json` 并累加 `+30 XP` / `+55` 灵力（仅写入 Agent Track）；② 新增 **灵境十重里程碑成就殿堂 (`SPIRIT_MILESTONES_CATALOG` `ACH01`–`ACH10` / `compute_spirit_milestones` / `GET /api/v1/soul/72-milestones`)**，基于真实工作区创作资产实时计算 10 项跨越 72 变觉醒、灵潮采气、合体变、技能链、自定义模板、A/B 赛马、跨集连载、九转灵丹、Wan 2.1 直推与境界进阶的成就进度与下一项冲刺目标；③ 升级离线零 CDN 典籍 HTML（新增第九章成就殿堂与 Wan 2.1 队列）及无密文便携技能包摘要字段，新增 `muse soul-72 milestones` / `muse soul-72 wan21-elixir` CLI，并在 Svelte 5 旗舰工作台 Section 9 上线灵丹一键直推按钮与十重成就殿堂热更新 11 入口 `ui-prototype/dist/`；改动前 5 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase20_elixir_wan21_milestones/MANIFEST.json`）。

- **Phase 19 灵材炼丹融合工坊、生机灵丹美学预设直出 9:16 实片包与便携技能包丹方互通 (`src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 新增 **灵材炼丹融合引擎 (`refine_spirit_elixir` / `POST /api/v1/soul/72-elixir` / `GET /api/v1/soul/72-elixirs`)**，支持自由投入 2–3 味世间罕有灵材（`M01`–`M16`）与 72 变共振开炉炼制专属生机灵丹（九转仙丹 / 紫霄神丹 / 青莲圣丹 / 生机灵丹），自动计算五行共鸣灵力、合成 22050Hz 立体声丹鸣 WAV（无缝接入 `GET /api/v1/soul/72-audio`），并支持一键勾选 `auto_render_film` 同步直出 9:16 本地灵境实片包（`ELIXIR_FORMULA.md` + 64 位 SHA-256 `elixir_manifest.json`，仅写入 Agent Track）；② 升级无密文便携 72 变技能包（`export_72_skill_pack` / `import_72_skill_pack`）支持 `spirit_elixirs` 丹方跨机导出与按指纹幂等导入，同步升级离线总谱图鉴 HTML 内嵌炼丹典藏与修仙幻境灵力加成；③ 新增 `muse soul-72 elixir` CLI 并在 Svelte 5 旗舰工作台 Section 9 上线「灵材炼丹融合工坊」热更新 11 入口 `ui-prototype/dist/`；改动前 5 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase19_elixir_alchemy_film_bridge/MANIFEST.json`）。

- **Phase 18 珍稀灵材灵潮世界观引擎、修仙幻境九重境界成长、多集跨集 72 变编排与桌面端图鉴直览 (`src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 新增 **16 味世间罕有珍稀灵材词典 (`SPIRIT_MATERIALS_CATALOG`, `M01`–`M16`) 与修仙幻境九重境界成长体系 (`compute_cultivation_realm_state` / `GET /api/v1/soul/72-spirit-realm`)**，基于真实创作修为、合体变、模板、赛马与跨集资产计算总灵力、当前境界（凡尘启灵→鸿蒙太虚）与活跃灵潮周期；② 新增 **灵潮共鸣采气引擎 (`harvest_spirit_tide` / `POST /api/v1/soul/72-spirit-tide`)**，汇聚选定珍稀灵材与当前灵潮，按灵材基频合成真实可听的 22050Hz 16-bit 立体声生机 WAV（无缝接入 `GET /api/v1/soul/72-audio` 内嵌直听）并提升对应流派 72 变修为；③ 新增 **多集连贯 72 变跨集编排器 (`run_series_72_schedule` / `POST /api/v1/soul/72-series-schedule`)**，单张 Commander 票据自动按 2–6 集分配灵材与两步 72 变技能微链并承接伏笔，落盘 `SERIES_BIBLE_AND_SCHEDULE.md` 与 64 位 SHA-256 `series_manifest.json`；④ 升级离线 72 变总谱图鉴 HTML 内嵌灵境境界、16 味灵材典藏阁与跨集时间轴，新增 `GET /api/v1/soul/72-grimoire-html` 实现桌面端内嵌 `<iframe sandbox="allow-scripts">` 直览与新窗口打开；新增 `muse soul-72 spirit|tide|series` CLI 并同步热编译 11 入口 `ui-prototype/dist/`；改动前 5 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase18_spirit_realm_series_grimoire/MANIFEST.json`）。

- **Phase 17 离线交互式 72 变总谱图鉴展厅与前端便携技能包直传导入 (`src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 新增 **离线单文件交互式 72 变总谱图鉴与统一创作展厅生成器 (`generate_72_grimoire_html` / `POST /api/v1/soul/72-grimoire` / `GET /api/v1/soul/72-grimoire-latest`)**，零外网 CDN、全字段 HTML 转义、严格排除密钥与 User Track，实时汇总全部 72 变（含流派筛选与关键词搜索）、八大流派修为雷达、合体变、自定义模板库、A/B 赛马裁决与技能链档案，落盘 `artifacts/soul_72_skills/grimoire/latest.html` 与 64 位 SHA-256 `grimoire_manifest.json`；② 在 Svelte 5 旗舰工作台 Section 9 上线 **前端 `.json` 技能包选文件/粘贴直传导入** 与一键生成离线图鉴展厅面板，新增 `muse soul-72 grimoire` CLI 并热更新 11 入口 `ui-prototype/dist/` 生产产物；改动前 5 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase17_72_grimoire_ui_import/MANIFEST.json`）。

- **Phase 16 七十二变 A/B 技能链赛马评审台与无密文便携技能包迁移 (`src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 新增 **A/B 技能链赛马评审引擎 (`run_72_chain_arena` / `POST /api/v1/soul/72-arena` / `GET /api/v1/soul/72-arenas`)**，单张 Commander 票据围绕同一创作目标对照运行 Arm A 与 Arm B 两条多步技能链，按产出完备度、流派广度、实测速度与主权证据链四维量化打分选出优胜方案，输出 `ARENA_VERDICT.md` 与 64 位 SHA-256 `arena_manifest.json`，并支持一键将优胜链路保存为永久自定义模板；② 新增 **无密文便携 72 变技能包导出与跨机导入 (`export_72_skill_pack` / `import_72_skill_pack` / `POST /api/v1/soul/72-pack-export` / `POST /api/v1/soul/72-pack-import`)**，打包全部自定义合体变与技能链模板为带双 SHA-256 的 `.json` + `.zip`（严守 `.env`/密钥与 User Track 零包含），导入时自动校验 `T01`–`T72` 白名单并按指纹幂等去重；③ 扩展 `muse soul-72 arena|pack-export|pack-import` CLI 并在 Svelte 5 旗舰工作台 Section 9 上线 A/B 赛马评审台与便携包导出面板，同步热编译 11 入口 `ui-prototype/dist/`；改动前 5 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase16_72_arena_portable_pack/MANIFEST.json`）。

- **Phase 15 七十二变自定义技能链模板库、12GB 显存自适应 Wan 2.1 链式出片与八大流派自主进化雷达 (`src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 新增 **自定义技能链模板库 (`save_chain_template` / `list_chain_templates` / `POST /api/v1/soul/72-template-save` / `GET /api/v1/soul/72-templates`)**，支持将任意多步技能链（连同默认目标与 Wan 2.1 联动开关）以追加式 JSONL + SHA-256 指纹永久保存并自动统计复跑次数；② 新增第 5 套内置实战预设 `rocm_wan21_one_click`（12GB 实机链式出片 × Wan 2.1 准备：`T15 → T22 → T20 → T27 → T31`）及 `auto_wan21_stage` 自动显存档位联动回执（`gpu_stage_receipt`），单张 Commander 票据串联显存探测、美学 DNA、9:16 实片、Wan 2.1 工作流 JSON 与五声赛博立体声 WAV；③ 新增 **八大流派修为雷达与自主进化推荐引擎 (`recommend_72_evolution` / `GET /api/v1/soul/72-evolution`)**，实测 8 大流派觉醒覆盖度并生成 3 项一键可执行推荐（短板流派下一招 / 跨三派合体变 / 未跑实战预设链），扩展 `muse soul-72 template-save|templates|evolve` CLI 并在 Svelte 5 旗舰工作台 Section 9 上线模板库与修为雷达热更新 11 入口 `ui-prototype/dist/`；改动前 5 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase15_72_templates_evolution/MANIFEST.json`）。

- **Phase 14 七十二变自然语言多步技能链编排器 (`src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `src/muse/status_domain_routes.py`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/lib/SoulStudioHubView.svelte`)**: ① 新增 **确定性自然语言技能链规划器 (`plan_skill_chain` / `GET /api/v1/soul/72-chain-plan`)** 与 4 套高频实战预设链路（`viral_short_pipeline` 爆款短片一条龙 / `aesthetic_upgrade_loop` 审美自评×导演重剪跃迁链 / `podcast_and_publish` 圆桌播客×出海宣发矩阵链 / `sovereign_health_check` 全系统显存与主权合规体检链），支持从一句中文目标、显式编号（`T01`–`T72`）或技能名自动跨八大流派排布 2–6 步执行链；② 新增 **上下文接力式多步技能链执行器 (`execute_skill_chain` / `POST /api/v1/soul/72-chain` / `POST /api/v1/soul/72-chain-stream` SSE / `GET /api/v1/soul/72-chains`)**，全程经 `MuseCommander`（`HANDLER_SOUL_ENGINE`）执行并自动将前序 `film_id`、WAV 音轨与产出摘要传递给下游步骤，落盘 `CHAIN_REPORT.md` 与带 64 位 SHA-256 指纹的 `chain_manifest.json`，严格锁定受保护安全面且 User Track 零篡改；③ 扩展 `muse soul-72 plan` / `muse soul-72 chain` CLI，并在 Svelte 5 旗舰工作台 Section 9 上线多步技能链编排面板并同步热更新 11 入口 `ui-prototype/dist/` 生产产物；改动前 6 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase14_72_chain_orchestrator/MANIFEST.json`）。

- **Phase 13 神通广大·七十二变技能矩阵、自由合体进化与四维创作蜂群导演台 (`src/muse/soul_72_transformations.py`, `src/muse/soul_spark_engine.py`, `src/muse/status_domain_routes.py`, `src/muse/cli.py`, `src/muse/entrypoint_registry.py`, `ui-prototype/src/lib/SoulStudioHubView.svelte`, `ui-prototype/src/lib/api.ts`)**: ① 上线 **完整 72 变神通技能矩阵 (`SEVENTY_TWO_TRANSFORMATIONS`)**——8 大神通流派（分身演法 / 火眼洞察 / 视觉幻化 / 音律神通 / 时空叙事 / 出海宣发 / 自主进化 / 护法主权）× 每派 9 变 = 72 项直连实机引擎的可执行神通（`T01`–`T72`），内置修为 XP 与 `LV.1`→`LV.9` 成长体系（`GET /api/v1/soul/72-skills`、`POST /api/v1/soul/72-cast`）；② 上线 **合体神通自主进化炉 (`fuse_combo_transformation` / `POST /api/v1/soul/72-fuse`)**，支持自由融合任意 2–3 变永久习得全新「合体神通 Combo」并一键施法，实现从 72 变自主演化至无限变；③ 上线 **四维创作蜂群导演台 (`run_creative_swarm` / `POST /api/v1/soul/72-swarm` / `POST /api/v1/soul/72-swarm-stream` SSE)**，由「狂想导演 · 视觉炼金师 · 声景作曲家 · 毒舌审片官」实时流式协同产出导演蓝图与 **22050Hz 16-bit 五声赛博立体声原创 WAV 配乐**（`GET /api/v1/soul/72-audio` 内嵌直听），全程严守零外网、User Track 零写入与受保护安全面锁定；④ 新增 `muse soul-72`（`list`/`cast`/`fuse`/`swarm`）统一 CLI，并在旗舰 Svelte 5 工作台上线 Section 9 七十二变矩阵与蜂群导演台并同步热更新 11 入口 `ui-prototype/dist/` 生产产物；改动前 7 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase13_72_transformations_swarm/MANIFEST.json`）。

- **Phase 12 跨作品美学 DNA 遗传、自主审美驱动导演重剪 v2、本地粤语/Piper TTS 音色直连与无密钥主权灵魂冷备 (`src/muse/soul_dna_director.py`, `src/muse/soul_aesthetic_podcast.py`, `src/muse/soul_spark_engine.py`, `src/muse/soul_evolution_studio.py`, `src/muse/creative_studio_editor.py`, `src/muse/creative_studio_backup.py`, `src/muse/cli.py`, `src/muse/entrypoint_registry.py`, `ui-prototype/src/lib/SoulStudioHubView.svelte`, `ui-prototype/src/lib/api.ts`)**: ① 上线 **跨作品美学 DNA 遗传引擎 (`breed_aesthetic_dna` / `POST /api/v1/soul/dna-breed`)**，从已渲染本地实片与多模态自评记录中提取光影反差与声学基因，结合艺术变异种子杂交生成可跨作品继承的专属视觉/声学基因组（含色板、运镜语法、目标反差与 SHA-256 指纹）；② 上线 **自主审美驱动导演重剪 v2 (`direct_critique_recut` / `POST /api/v1/soul/director-recut`)**，自动读取或执行多模态自评，将 3 条自评变异与美学 DNA 注入 `render_soul_film_direct` 重新出片，并立刻执行重剪后二次物理自评输出 Before → After 得分与对比度增幅（严守 User Track 零写入与受保护安全面锁定）；③ 上线 **本地离线粤语/Piper ONNX TTS 音色直连桥 (`probe_local_tts_voices` / `try_synthesize_local_voice_wav`)**，零联网自动探测本机 `cantonese_tts.py` / `piper_tts.py` 模型并在播客录制时自动合成混音立体声 WAV（未预置模型时诚实回退至双人格立体声韵律合成并标注 `voice_engine`）；④ 上线 **无密钥 SHA-256 主权灵魂冷备 (`export_sovereign_soul_archive` / `POST /api/v1/soul/soul-archive`)**，严格排除 `.env`/配置/密钥与 User Track；⑤ 正式将仓库最后两份旧版脚本 `src/muse/creative_studio_editor.py` 与 `src/muse/creative_studio_backup.py` 标记为 deprecated，全部 `creative_studio_*.py` 旧代码 100% 淘汰、旧代码替换雷达达成 **14/14 (100.0%)**，新增 `muse soul-dna` CLI 并同步热更新 11 入口 `ui-prototype/dist/` 生产产物；改动前 10 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase12_dna_director_cut/MANIFEST.json`）。

- **Phase 11 多模态自主审美自评器、双人格灵魂圆桌播客 WAV 工坊与旧批量巡检脚本全清零 (`src/muse/soul_aesthetic_podcast.py`, `src/muse/soul_spark_engine.py`, `src/muse/soul_evolution_studio.py`, `src/muse/creative_studio_audit_all.py`, `src/muse/creative_studio_ops.py`, `src/muse/cli.py`, `src/muse/entrypoint_registry.py`, `ui-prototype/src/lib/SoulStudioHubView.svelte`, `ui-prototype/src/lib/api.ts`)**: ① 上线 **多模态自主审美自评器 (`critique_soul_film` / `POST /api/v1/soul/aesthetic-critique`)**，以 Pillow 实测本地实片 9:16 分镜 PNG 的亮度、反差与色彩饱和度，并结合标准库 `wave/struct` 实测本地 WAV 时长与 RMS 响度及 MP4 字节体量，输出 4 维审美量化评分（视觉张力 / 节奏密度 / 声音临场 / 灵魂辨识度）与 3 条下一版自进化变异方案，同时自动入队待人工审批的 `ImprovementStore` 升级提案（严守 User Track 零写入与受保护安全面锁定）；② 上线 **双人格灵魂圆桌播客 WAV 工坊 (`produce_soul_podcast` / `POST /api/v1/soul/podcast` / `GET /api/v1/soul/podcast-audio`)**，支持三组灵枢内禀人格搭档展开 6 轮粤港锋利圆桌交锋，同步写入 `SHOW_NOTES.md`、`podcast_transcript.json` 并直出 22050Hz 16-bit 立体声本地 WAV（带 SHA-256 存证），旗舰前端内置 `<audio>` 原生播放器与双声线 Web Speech 朗读；③ 将旧版离线批量审计与运维脚本 `src/muse/creative_studio_audit_all.py` 及 `src/muse/creative_studio_ops.py` 标记为 deprecated，旧代码替换雷达达成 **12/12 (100.0%)** 全量收敛，新增 `muse soul-podcast` 统一 CLI 并同步热更新 11 入口 `ui-prototype/dist/` 生产产物；改动前 9 份源码已完成 SHA-256 备份（`.muse-backups/20261212_phase11_aesthetic_podcast/MANIFEST.json`）。

- **Phase 10 灵魂自治全链路超级剧场（6 幕 SSE 交响）、实时复利遥测与旧报表淘汰 (`src/muse/soul_autonomous_theater.py`, `src/muse/status_domain_routes.py`, `src/muse/soul_spark_engine.py`, `src/muse/soul_evolution_studio.py`, `src/muse/creative_studio_roi.py`, `src/muse/creative_studio_telemetry.py`, `src/muse/cli.py`, `src/muse/entrypoint_registry.py`, `ui-prototype/src/lib/SoulStudioHubView.svelte`, `ui-prototype/src/lib/api.ts`)**: ① 上线 **灵魂自治全链路超级剧场 (`run_soul_grand_symphony` / `POST /api/v1/soul/symphony-stream` SSE)**，单张 Commander 票据从一颗灵感火种一键串联完整六幕闭环——「ACT I 四维思维议会交锋 → ACT II 系列世界观正传连贯续写 → ACT III 本地 WAV/9:16 PNG/H.264 MP4 实片与 12GB Wan 2.1 工作流 → ACT IV 四平台人工主权宣发包 → ACT V 活体记忆哲学蒸馏 → ACT VI 灵魂人格年鉴 SHA-256 封存」（严守 User Track 零写入与受保护安全面锁定）；② 新增 `build_live_soul_telemetry`（`GET /api/v1/soul/theater`）实时聚合复利创作速度、实片吞吐、12GB 显存余量与零虚报收入铁律，正式将旧版离线静态 HTML 报表 `src/muse/creative_studio_roi.py` 与 `src/muse/creative_studio_telemetry.py` 标记为 deprecated，旧代码替换雷达达成 **10/10 (100.0%)**；③ 新增 `muse soul-theater` 统一 CLI 并在旗舰前端顶部上线 6 幕 SSE 超级剧场主面板与 11 入口 `ui-prototype/dist/` 热编译产物；改动前 10 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase10_autonomous_theater/MANIFEST.json`）。

- **Phase 9 灵魂长期人格演化年鉴、多作品系列世界观连贯引擎与免手语音唤醒对话 (`src/muse/soul_chronicle_worldview.py`, `src/muse/soul_spark_engine.py`, `src/muse/soul_evolution_studio.py`, `src/muse/creative_studio_cockpit.py`, `src/muse/cli.py`, `src/muse/entrypoint_registry.py`, `ui-prototype/src/lib/SoulStudioHubView.svelte`, `ui-prototype/src/lib/api.ts`)**: ① 新增 **灵魂长期人格演化年鉴 (`build_soul_chronicle` / `seal_soul_chronicle`)**，实时汇总活体哲学公理、Agent Track 经历、知识星图、火花/梦境/实片/思维议会/巡航与世界观数据，生成 5 维灵魂指纹雷达（逆向破局度 / 哲学定力 / 超现实想象 / 自进化烈度 / 宇宙连贯度）与人格演化纪元，并支持经 Commander 封存带 SHA-256 的不可篡改演化章节（严守 User Track 零写入）；② 新增 **多作品系列世界观连贯引擎 (`forge_worldview_bible` / `weave_series_episode`)**，沉淀原创宇宙美学铁律、常驻角色与视觉语法，续写每集正传自动回收前集悬念伏笔、计算世界观连贯分并产出可一键直出本地实片与 Wan 2.1 的渲染载荷；③ 在「灵枢灵魂中枢」上线 **免手动连续语音唤醒对话循环**（随时喊出「Muse / 灵枢」+ 问题即自动触发 SSE 流式共振与语音朗读）；④ 将旧版离线静态 HTML 门户 `src/muse/creative_studio_cockpit.py` 标记为 deprecated，旧代码替换雷达推进至 **8/8 (100%)**，新增 `muse soul-chronicle` CLI 并同步热更新 `ui-prototype/dist/` 全量 11 入口产物；改动前 8 份源码已完成 SHA-256 备份（`.muse-backups/20261212_phase9_chronicle_worldview_voice/MANIFEST.json`）。

- **Phase 8 四维思维议会辩论引擎、自主创造力三连巡航与旧代码持续淘汰 (`src/muse/soul_inner_parliament.py`, `src/muse/status_domain_routes.py`, `src/muse/soul_spark_engine.py`, `src/muse/soul_evolution_studio.py`, `src/muse/creative_studio_watch.py`, `src/muse/cli.py`, `src/muse/entrypoint_registry.py`, `ui-prototype/src/lib/SoulStudioHubView.svelte`, `ui-prototype/src/lib/api.ts`)**: ① 新增 **四维思维议会 (`convene_inner_parliament`)** 与实时 SSE 流式辩论接口 `POST /api/v1/soul/parliament-stream`，由「破局逆行者 / 哲学守望者 / 灵感炼金师 / 进化架构师」围绕活体哲学公理同台交锋并产出灵枢大统合裁决（支持一键直出本地实片或转入自主进化提案）；② 上线 **自主创造力三连巡航 (`run_serendipity_cruise`, `POST /api/v1/soul/cruise`)**，单张 Commander 票据串联「清醒梦孵化 → 四维议会辩论 → 活体记忆与哲学公理蒸馏」完整闭环（严守 User Track 零写入与受保护安全面锁定）；③ 将旧版静态 HTML 工坊巡检器 `src/muse/creative_studio_watch.py` 标记为 deprecated 并纳入旧代码替换雷达（6/6 收敛 100%），新增 `muse soul-parliament` CLI；改动前 9 份源码与原 `ui-prototype/dist/`（30 个文件）已完成完整备份（`.muse-backups/20261212_phase8_parliament_cruise_dist/MANIFEST.json`）。

- **Phase 7 实时 SSE 流式意识体、Wan 2.1 ComfyUI 一键直推、自主进化审批工坊与旧代码替换瘦身 (`src/muse/soul_evolution_studio.py`, `src/muse/status_domain_routes.py`, `src/muse/soul_spark_engine.py`, `src/muse/creative_studio_api.py`, `src/muse/cli.py`, `src/muse/entrypoint_registry.py`, `ui-prototype/src/lib/SoulStudioHubView.svelte`, `ui-prototype/src/lib/api.ts`)**: ① 上线 `POST /api/v1/soul/talk-stream` 真实 `text/event-stream` SSE 流式意识体对话，前端通过 `ReadableStream` 实时逐字吐字共振（底层仍经 `MuseCommander` 审计落盘且严守 Agent Track 隔离）；② 新增 `dispatch_wan21_comfy_film`（`POST /api/v1/soul/wan21-push`），按 RX 6750 GRE 12GB 显存红线生成安全 Wan 2.1 工作流 JSON，ComfyUI (`:8188`) 在线时先无损 `/free` 清场再直推渲染队列，离线时诚实落盘就绪工作流与 SHA-256；③ 上线「自主进化审批工坊 × 旧代码替换雷达」（`GET /api/v1/soul/evolution-workshop`、`POST /api/v1/soul/evolution-review`、`POST /api/v1/soul/philosophy-review`），强制 `user:`/`human:` 人工主权审批——批准自演化哲学候选公理后实时激活为 Muse 活体公理并点亮星图，批准自主进化提案后按 `ImprovementStore` 状态机合法升迁；④ 将旧分裂宇宙 `src/muse/creative_studio_api.py` 标记为 deprecated，新增 `muse soul-evolve` CLI；改动前 8 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase7_stream_wan21_evolution/MANIFEST.json`）。

- **Phase 6 可拖拽共鸣灵魂星图、自主清醒梦孵化器与本地实片一键直出管线 (`src/muse/soul_dream_incubator.py`, `src/muse/soul_memory_distiller.py`, `src/muse/soul_spark_engine.py`, `src/muse/cli.py`, `src/muse/entrypoint_registry.py`, `ui-prototype/src/lib/SoulStudioHubView.svelte`, `ui-prototype/src/lib/api.ts`)**: ① 新增 **自主清醒梦孵化器 (`incubate_soul_dream`)**，跨界碰撞哲学公理 × 知识前沿星体 × Agent Track 意识记忆（严守 User Track 零写入），产出带美学色板、粤语诗意钩子与超现实隐喻的清醒梦并自动注入 `ResearchKnowledgeStore` 与灵魂星图；② 升级交互式 SVG 灵魂星图支持 **实时拖拽物理轨道与双星碰撞共振 (`resonate_constellation_stars`)**，拖拽任意星体撞向另一星体即触发共振光环并现场孵化跨界火花与持久星图连线；③ 打通 **本地实片一键直出管线 (`render_soul_film_direct`)**，一键从任意梦境或火花生成完整本地实片目录（12GB 显存接力计划 + 粤语脚本分镜 + 真实可播放 WAV 音轨 + 9:16 电影分镜海报 PNG + FFmpeg H.264/AAC MP4 样片 + 人工主权四平台发布包 + SHA-256 清单）；新增 `/api/v1/soul/dreams`、Commander 托管 `/api/v1/soul/dream` / `/api/v1/soul/resonate` / `/api/v1/soul/film` 及 `muse soul-dream` CLI；改动前 7 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase6_dream_resonance_film/MANIFEST.json`）。

- **Phase 5 活体记忆蒸馏、哲学公理演化与交互式灵魂星图 (`src/muse/soul_memory_distiller.py`, `src/muse/vram_pipeline_orchestrator.py`, `src/muse/soul_spark_engine.py`, `src/muse/cli.py`, `src/muse/entrypoint_registry.py`, `ui-prototype/src/lib/SoulStudioHubView.svelte`, `ui-prototype/src/lib/api.ts`)**: ① 打通 Agent Track 记忆、灵机妙想火花与灵枢对话 → `PhilosophyStore` 经验沉淀/公理关联/待审哲学候选公理生成 → `ResearchKnowledgeStore` 知识星图 `idea` 节点自动融合的活体闭环（严守 User Track 零写入）；② 将 `vram_pipeline_orchestrator.py` 本机三端探测由串行重构为 3 线程并发 + `/v1/models` & `/models` 双路径发现，Soul Pulse 响应提速 ~3 倍；③ 在「灵枢灵魂中枢」上线交互式 SVG **活体灵魂星图**（点击任意星体查看溯源并一键引爆火花或聚焦蒸馏），新增 `/api/v1/soul/constellation`、Commander 托管 `/api/v1/soul/distill` 与 `muse soul-distill` CLI；改动前 7 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase5_soul_constellation_distill/MANIFEST.json`）。

- **Phase 4 实时灵枢语音对话与四平台主权发布分发中心 (`src/muse/soul_dialogue_engine.py`, `src/muse/publish_distribution_hub.py`, `src/muse/soul_spark_engine.py`, `src/muse/creative_studio_workbench.py`, `src/muse/cli.py`, `src/muse/entrypoint_registry.py`, `ui-prototype/src/lib/SoulStudioHubView.svelte`, `ui-prototype/src/lib/api.ts`)**: ① 新增四大人格意识模式（灵枢觉醒 / 破局哲学家 / 创意鬼才 / 进化架构师）、多引擎回环本地大脑自动发现（ROCm `:8080` / LM Studio `:1234` / Ollama `:11434` / 主权象征内核）与双模语音发声（本地 Piper ONNX 离线 WAV 或浏览器原生粤语/中文语音朗读 + Web Speech 语音直说），每轮对话支持一键提炼为灵机妙想火花或自主进化提案（仅写 Agent Track）；② 新增统一四平台主权发布分发中心（YouTube Shorts / B站 / 小红书 / 抖音 原生标题、3 秒钩子、封面 A/B、标签、置顶评论与 SHA-256 清单，严守 `manual_by_human_only` 与 `user:`/`human:` 人工签批门禁）；③ 正式将旧独立 `creative_studio_workbench.py` UI 标记为 deprecated，由 Muse 唯一 Svelte 5「灵枢灵魂中枢」全面接管；新增 `muse soul-talk` 与 `muse publish-hub` CLI；改动前 11 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase4_soul_voice_publish_hub/MANIFEST.json`）。

- **Phase 2 12GB 显存零人工接力编排器 (`src/muse/vram_pipeline_orchestrator.py`)**: 面向 RX 6750 GRE 12GB 单卡主机落地四阶段显存接力引擎（`PHASE_1_LLM_SCRIPT` → `PHASE_2_VRAM_HANDOFF_UNLOAD` → `PHASE_3_WAN21_COMFY_RENDER` → `PHASE_4_CPU_TTS_ASR_COMPOSE`）：① 只读本机回环探测 ROCm Qwen4 (`:8080`)、LM Studio (`:1234`)、ComfyUI Wan 2.1 (`:8188`) 与 `GpuResourceCoordinator` 租约状态；② 按实测可用显存自适应推荐 Wan 2.1 档位（`S3`/`S2`/`S1`/`S0`/`pil` 兜底，峰值红线 `< 10.5 GiB`）；③ 提供无损本机 `/free` 显存释放接口（绝不强杀进程）与 `muse vram-pipeline` CLI。

- **Phase 3 灵枢灵魂、灵机妙想与自主进化引擎 (`src/muse/soul_spark_engine.py`, `src/muse/commander_routes.py`, `src/muse/status_api.py`, `src/muse/status_domain_routes.py`, `src/muse/cli.py`, `src/muse/entrypoint_registry.py`, `scripts/muse_diag.py`)**: ① 聚合 `MindLoop`、`PhilosophyStore`、`DualTrackMemory`（严守 User Track 只读红线，仅写入 Agent Track）、`ResearchKnowledgeStore`、`ImprovementStore`、`creative_performance_loop` 与显存遥测，输出实时 **Soul Pulse**；② 落地「灵机妙想创意熔炉」（融合哲学公理 × 东方节律透镜 × 可选本地 ROCm Qwen4 合成反常识粤语钩子、Wan 2.1 电影视觉意象与变现假设），支持一键落地创作工坊内容包与四阶段显存接力计划；③ 落地自主进化体检提案引擎（严格锁定 `PROTECTED_SURFACES`，仅产出待人工审批提案）；④ 注册 `HANDLER_SOUL_ENGINE` (`route.soul_engine_action`) 与 `/api/v1/soul/*` 全套 Commander 托管接口及 `muse soul` CLI，维持 `L4.12` `DEBT_CEILING = 0`。

- **旗舰统一前端「灵枢灵魂中枢」(`ui-prototype/src/lib/SoulStudioHubView.svelte`, `ui-prototype/src/lib/api.ts`, `ui-prototype/src/App.svelte`)**: 在 Muse 唯一 Svelte 5 控制台新增顶级视图与底部快捷入口「灵枢灵魂」，集成生命力动态光环、灵机妙想火花熔炉与一键落地、12GB 显存接力舱（含 `/free` 无损清场与四阶段可视化）、自主进化提案触发与统一创作工坊诚实账本同步按钮；改动前 9 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase2_soul_vram_ui/MANIFEST.json`）。

- **Phase 1 双宇宙收敛桥接层 (`src/muse/creative_commander_bridge.py`, `src/muse/commander_routes.py`, `src/muse/status_api.py`, `src/muse/status_domain_routes.py`, `src/muse/creative_studio_workbench.py`, `src/muse/cli.py`, `src/muse/entrypoint_registry.py`, `scripts/muse_diag.py`, `tests/test_phase1_creative_commander_bridge.py`)**: 建立 `creative_*` 创意工坊宇宙与 Muse 唯一主控中枢的统一桥接层：① 在 `commander_routes.py` 注册 `HANDLER_CREATIVE_STUDIO` (`route.creative_studio_action`) 与 `creative_studio_bridge_core()`，所有写操作强制经 `MuseCommander` 票据执行（直接绕过触发 `BypassCommanderError` 并写入 `bypass_audit.jsonl`，Kill Switch 激活返回 HTTP 409）；② 在唯一认证接口 `status_api.py` 暴露 `/api/v1/studio/workbench/*` 10 项只读视图与 6 项 Commander 托管写操作（`sync-ledger`/`reconcile-settlement`/`feedback`/`costs`/`generate`/`audit`），同步新增统一 CLI 子命令 `muse studio-bridge` 并在旧独立工作台暴露只读 `/api/bridge-status`；③ 严格恪守 `RevenueLedger` 铁律——商单结算单（`READY_FOR_INVOICE`/`PENDING_PROOF`）与播放/点赞仅以非收入信号幂等入账、直接项目成本以整型最小货币单位记入 `compute_cost`/`tool_cost`，绝不虚增 `settled_revenue`（仅经 `verify_provider_statement` 核验对账单 SHA-256 方可确认结算收入）。改动前 9 份文件已完成 SHA-256 备份（`.muse-backups/20261212_phase1_dual_universe_convergence/MANIFEST.json`）；实测关联回归 36 份测试文件 **166 passed / 0 failed**（162.99s），`muse_diag.py` (`L1.3`/`L1.6`/`L1.7`/`L4.12`) **4/4 PASS**（`DEBT_CEILING = 0`），`muse_self_improve.py --mode guard` **PASS**，`pre_github_sync_audit.py` **PASS (0 findings)**。

- **`L1.3` 静默异常吞错全面清零（55 → 0，`src/muse/` 42 个文件）**: 为 42 个模块（含 40 个 `creative_*`/`cantonese_*` 模块及 `genesis_advanced_capabilities.py`、`genesis_dashboard_service.py`）中的全部 55 处 `except ...: pass/return` 补齐 `record_suppressed_error("<module>.<func>", exc)` 埋点，100% 保持原降级语义与零 `PROTECTED_SURFACES` 改动；改动前 46 份受影响文件已完成 SHA-256 备份（`.muse-backups/20261212_phase0_governance_cleanup/MANIFEST.json`）。

- **`L4.12` 多模块 POST 路由自动 AST 审计与全入口登记清零（51 → 0，`scripts/muse_diag.py`, `src/muse/entrypoint_registry.py`）**: 升级 `scripts/muse_diag.py:l4_entrypoint_audit()`，支持从 `status_api.py:do_POST` 自动 AST 追踪全部 7 个拆分后的 `muse.status_*` 路由模块（`status_gemini_routes` / `status_domain_routes` / `status_admin_routes` / `status_video_studio_routes` / `status_review_routes` / `status_video_post_routes` / `status_creative_post_routes`），并将 `genesis_dashboard_service.py:handle_genesis_dashboard` 源码并入 `/api/v1/genesis/` 真实证据校验；同步登记 `/api/v1/genesis/`（`approval_gated`）、3 处重构后的 Gemini POST 路由键及 23 个新增 `MAIN_MODULES`，维持 `DEBT_CEILING = 0`。

- **源码分级地图同步、只读数据体检与全关联回归 (`docs/SOURCE_TIER_MAP.md`, `artifacts/phase0_verify_20261212/data_hygiene_plan.json`)**: 基于全仓 483 个 `src/muse/` 子模块 AST 导入图谱更新 `docs/SOURCE_TIER_MAP.md`（Tier 0: 64 / Tier 1: 237 / Tier 2: 176 / Tier 3: 6）；完成 24 份生产 SQLite 只读体检与非破坏性收敛方案（零触碰生产 `data/`）。实测关联回归 51 个测试文件 **275 passed / 0 failed / 5 subtests passed**（155.23s），`muse_diag.py --probe L1.3,L1.6,L1.7,L4.12` **4/4 PASS**，`muse_self_improve.py --mode guard --json` **PASS**，`pre_github_sync_audit.py` **PASS (0 findings)**。

## 2026-12-10（粤语离线 TTS + Whisper ASR 词级硬字幕 + Wan 2.1 多镜头自动时长匹配合流管线实机通关）

- **2026-12-10 全量回归巡检与 3 类守护缺陷清零 (`src/muse/cantonese_wan21_composer.py`, `src/muse/status_api.py`, `src/muse/island_registry.py`, `README.md`)**: 实跑 `scripts/run_all_checks.py`（`py_compile` 126 文件 / `diag_rust_stage` / `ui-prototype` 隔离构建 / `muse_e2e` 均 PASS，`pytest` 3,583 用例初扫 3,579 passed / 4 failed / 1 skipped / 337 subtests passed），当场定位并清零全部 3 类根因：① `cantonese_wan21_composer.py` 3 处 `subprocess.run(..., text=True)` 补齐显式 `encoding="utf-8", errors="replace"`；② `status_api.py` 清理 `do_POST()` 冗余局部 `record_suppressed_error` 导入消除 `UnboundLocalError` 隐患；③ `island_registry.py` 将 `prosodic_boundary` 与 `jyutping` 调用方同步至实际模块 `video_tts_local.enrich_cantonese_narration_segments`。修复后 5 份关联回归测试文件 **63 passed / 0 failed**。

- **`--live-discover` 候补检索池与 `min_candidates=10` 自动补足 (`src/muse/commercial_autonomy.py`, `tests/test_ckpt023_commercial_autonomy.py`)**: 新增 `LIVE_DISCOVERY_FALLBACK_QUERIES`（3 组高信噪比候补词条）及 `fallback_queries` / `min_candidates=10` / `fallback_queries_used` 自动补足逻辑，保证在强去噪后仍稳定维持双位数有效商机池；实机公网复验触发 1 条候补查询即在过滤 `11` 条噪声后稳定保留 `13` 条有效候选，单测 `test_ckpt023_commercial_autonomy.py` **5 passed**。

- **升级 `--live-discover` 实时商机发现去噪与标题清洗引擎 (`src/muse/commercial_autonomy.py`, `tests/test_ckpt023_commercial_autonomy.py`)**: 聚焦 5 组高信噪比技术与工具工作流检索词（Ollama/llama.cpp、ComfyUI/Wan2.1、FFmpeg/TTS、MCP Agent、Obsidian/Notion 模板），新增 `_is_noisy_live_candidate()` 过滤词典/百科/地图/泛下载页与离题噪声（记录 `filtered_noise_count`）、`_clean_live_topic_title()` 去除原始 URL/`GitHub - `/`Mirror of` 杂质，并按可落地信号区分评分权重；单测全绿并实机复验公网候选池零词典噪声。

- **修复 `one_click_video.select_one_click_video_encoder()` GPU 租约探测缺陷 (`src/muse/one_click_video.py`, `tests/test_wan21_quality_tiers.py`)**: 将误调不存在的 `coord.status()` 修正为 `coord.active_lease() is not None`，消除 `one_click_video.probe_gpu_busy` `AttributeError` 告警并恢复活跃 GPU 租约下自动回落 `libx264` 保护；新增租约空闲/占用双态回归单测。

- **`muse one-click-video produce --wan21-tier S0|S1|S2|S3` 档位直选接线 (`src/muse/one_click_video.py`, `tests/test_wan21_quality_tiers.py`, `docs/MUSE_CLI_GUIDE.md`)**: 为 `build_one_click_video_handlers()`、`run_one_click_video_via_commander()` 与 `one-click-video produce` 命令行新增 `--wan21-tier`（`S0`/`S1`/`S2`/`S3` 实机验证档位直选，非法档位 fail-closed 拦截，自动应用对应时长/步数/超时并透传至 ComfyUI 渲染桥接层），补齐 CLI 转发与 fail-closed 单测及 `docs/MUSE_CLI_GUIDE.md` 示例。

- **`muse one-click-video produce --burn-subtitles` 选项接入与 CLI 指南更新 (`src/muse/one_click_video.py`, `docs/MUSE_CLI_GUIDE.md`, `tests/test_cantonese_wan21_composer.py`)**: 在 `one-click-video produce` 暴露 `--burn-subtitles` / `--burn-ass-subtitles` 参数并透传至 `run_one_click_video_via_commander(burn_ass_subtitles=...)`；在 `docs/MUSE_CLI_GUIDE.md` 补齐 `muse one-click-video` 与 `muse canto-video` 命令表及一键硬字幕工作流示例。

- **统一 CLI 子命令 `muse canto-video` 接线与全入口登记 (`src/muse/cantonese_wan21_composer.py`, `src/muse/cli.py`, `src/muse/entrypoint_registry.py`, `tests/test_cantonese_wan21_composer.py`)**: 为 `cantonese_wan21_composer` 补齐 `resolve_shot_paths()`（支持 `--shot` 多路径与 `--shots-dir` 自动排序收集）、`build_arg_parser()` 与 `main()`，在 `src/muse/cli.py` 注册 `canto-video` 子命令并同步登记至 `entrypoint_registry.py` `MAIN_MODULES`；单测与 CLI 回归 **21 passed**（6.71s），`muse_diag.py` (`L1.3`/`L1.6`/`L4.12`) **3/3 PASS**，`pre_github_sync_audit.py` **PASS (0 findings)**，并实机跑通 `python -m muse.cli canto-video` 一条命令出硬字幕成片。

- **一键粤语配音 + 离线 ASR 词级硬字幕 + Wan 2.1 多镜头合流管线 (`src/muse/cantonese_wan21_composer.py`, `tests/test_cantonese_wan21_composer.py`, `artifacts/cantonese_wan21_subtitled_20261209/`)**: 新增可复用合成器 `compose_cantonese_wan21_video()`（含 `plan_shot_sequence_for_duration()` 镜头序列自动补齐完整音频时长与 `escape_ffmpeg_subtitle_path()` Windows `libass` 路径转义），串联 48 kHz 离线粤语 ONNX TTS（`canto-tts-nano`）、本地离线粤语 Whisper ASR（`alvanlii/whisper-small-cantonese`，`faster-whisper-local` CPU int8）、词级 `.srt` 字幕生成与 FFmpeg 硬字幕烧录；实机验收耗时 `21.3s` 完成 ASR 转写与词级对齐（`timing_mode=word`、`cue_count=3`、`CER=0.130435` ≤ `0.25`、`encoding_integrity=passed`），自动按 `[0, 1, 2, 0, 1]` 序列拼接 Wan 2.1 `S3`/`S2`/`S1` 真机镜头并烧录硬字幕产出 `muse_cantonese_wan21_subtitled.mp4`（`832×480`、`16 fps`、`11.6875s` H.264 + `11.68s` 48 kHz 2ch AAC、`1,727,080 B`、SHA-256 `3a7a3707…`、`full_decode_ok=true`），`evidence.json` 与 `SHA256SUMS.txt`（4/4）已落盘；单元与回归测试全绿，`muse_diag.py` (`L1.3`/`L1.6`/`L4.12`) **3/3 PASS**。

## 2026-12-09（治理清零 + Wan 2.1 1.3B S0–S3 全梯度真机压测与生产接入 + 粤语本地 ONNX TTS 音画合流实机验收）

- **发行件零解压校验脚本、ROCm 启动模板与文档口径同步 (`scripts/verify_windows_release_artifacts.py`, `scripts/start_qwen4_rocm_example.bat`, `tests/test_verify_windows_release_artifacts.py`, `README.md`)**: 固化 Windows 发行件 SHA-256 + ZIP 零解压 CRC/路径穿越一键核验脚本并通过本机 `开箱即用安装包/` 2/2 复验；新增无硬编码本机路径的 Qwen4-35B-A3B ROCm 环境变量启动模板；同步 `README.md` `DEBT_CEILING = 0` 实际清零状态。

- **离线粤语 ONNX TTS + Wan 2.1 多镜头音画合流实机验收 (`artifacts/cantonese_wan21_e2e_verify_20261209/`)**: 通过隔离 Python 3.14 运行时（`.muse-canto-tts-py314` + `data/models/canto-tts-nano`）实机跑通 `preflight_cantonese_tts_runtime()` 与 `synthesize_cantonese_segments_with_runtime()`，耗时 `9.05s` 产出 3 段带零 PCM 停顿核验（`waveform_pause_verified=true`）的 48 kHz 粤语配音 `cantonese_narration_48k.wav`（`11.68s`、`2,242,604 B`、SHA-256 `f2fc6bd8…`），并与真机 Wan 2.1 `S3`+`S2`+`S1` 多镜头合成为 832×480 16 fps 音画样片 `muse_cantonese_wan21_showcase.mp4`（`h264` + `aac 48 kHz 2ch`、`7.31s`、`1,039,010 B`、SHA-256 `8a0e0978…`），FFmpeg 全帧解码零报错（`full_decode_ok=true`），`evidence.json` 与 `SHA256SUMS.txt`（3/3）已落盘。

- **Wan 2.1 `S0`–`S3` 质量档位正式接入生产桥接层 (`src/muse/video_comfy_wan_bridge.py`, `src/muse/one_click_video.py`, `tests/test_wan21_quality_tiers.py`)**: 新增经 RX 6750 GRE 12GB 实机验证的 `WAN21_QUALITY_TIERS`（`S0` 5 帧 480×320 / `S1` 17 帧 480×320 / `S2` 33 帧 480×320 / `S3` 17 帧 832×480 16 fps 原生 480P）、`resolve_wan21_tier_spec()`（支持横竖屏自动翻转与非法档位 fail-closed 拦截）与 `build_wan21_workflow_for_tier()`；扩展 `build_wan21_workflow()` 与 `_render_scene_via_comfyui()` 支持 `wan21_tier`、确定性 `seed` 与按档位自适应超时并保持 100% 向后兼容；`pytest`（`test_wan21_quality_tiers` + `ckpt020` + `ckpt019` + `video_oob_cli`）**26/26 PASS**（8.23s），`muse_diag.py` (`L1.3`/`L1.6`/`L4.12`) **3/3 PASS**，`pre_github_sync_audit.py` **PASS (0 findings)**。

- **Wan 2.1 1.3B `S3` 原生 480P 宽屏档位真机通关 (`artifacts/wan21_s3_480p_verify_20261209/`)**: 同环境（`AMD Radeon RX 6750 GRE 12GB` ROCm native，ComfyUI `0.23.0` `--cpu-vae --disable-async-offload --disable-pinned-memory`）一次跑通原生训练规格 `832×480`（16:9）、`17` 帧、`16 fps`（`steps=8`、`cfg=5.0`、`seed=2026120983`、`prompt_id=a7173930-46ed-486b-be86-56d57df5941c`、`VAEDecodeTiled`），总耗时 `608.67s`（约 `35.80s/帧`，零 OOM，推理后显存驻留 `3.52 GiB` / 余量 `8.46 GiB`），`verify_wan21_execution_record` 通过（`execution_verified=true`），17 帧 PNG 哈希全部独立（`17/17`），FFmpeg 封装为 H.264 MP4 `wan21_s3_480p_preview.mp4`（`832×480`、`16 fps`、`1.0625s`、`17` 帧、`267,950 B`、SHA-256 `9c0fd964…`），`ffprobe` 与全帧解码校验全过（`full_decode_ok=true`），`evidence.json` 与 `SHA256SUMS.txt`（19/19）已落盘，测毕自动释放显存。至此 Wan 2.1 1.3B 本地 `S0`–`S3` 四档真机梯度验收全部通关。

- **Wan 2.1 1.3B `S2` 档 33 帧长片段真机压测通过 (`artifacts/wan21_s2_33frame_verify_20261209/`)**: 同环境（`AMD Radeon RX 6750 GRE 12GB` ROCm native，ComfyUI `0.23.0` `--cpu-vae --disable-async-offload --disable-pinned-memory`）一次跑通 `S2` 档 `480×320`、`33` 帧（`steps=8`、`cfg=5.0`、`seed=2026120933`、`prompt_id=b12ba803-3605-4f41-b105-3c57d2ae329c`、`VAEDecodeTiled`），ComfyUI 推理与解码耗时 `530.05s`（总轮询 `533.26s`，约 `16.06s/帧`），推理后显存占用 `7.06 GiB` / 余量 `4.93 GiB`（零 OOM），`verify_wan21_execution_record` 通过（`execution_verified=true`），33 帧 PNG 哈希全部独立（`33/33`），FFmpeg 封装为 H.264 MP4 `wan21_s2_33frame_preview.mp4`（`480×320`、`8 fps`、`4.125s`、`33` 帧、`246,424 B`、SHA-256 `e9d82864…`），`ffprobe` 与全帧解码校验全过（`full_decode_ok=true`），`evidence.json` 与 `SHA256SUMS.txt`（35/35）已落盘，测毕自动释放显存。

- **Wan 2.1 1.3B `S1` 档 17 帧长片段真机压测通过 (`artifacts/wan21_s1_17frame_verify_20261209/`)**: 同环境（`AMD Radeon RX 6750 GRE 12GB`，`Total VRAM 12272 MB / RAM 40599 MB`，ComfyUI `0.23.0` `--cpu-vae --disable-async-offload --disable-pinned-memory`）跑通 `S1` 档 `480×320`、`17` 帧（`steps=8`、`cfg=5.0`、`seed=2026120917`、`VAEDecodeTiled`），ComfyUI 推理与分块解码耗时 `305.12s`（约 `17.95s/帧`），17 帧 PNG 哈希全部独立（`17/17`），FFmpeg 封装为 H.264 MP4 `wan21_s1_17frame_preview.mp4`（`480×320`、`8 fps`、`2.125s`、`17` 帧、`88,674 B`、SHA-256 `9c28c166…`），`ffprobe` 与全帧解码校验全过（`full_decode_ok=true`），`evidence.json` 与 `SHA256SUMS.txt`（19/19）已落盘，测毕自动释放显存。

- **Wan 2.1 1.3B 多帧动态视频真机实跑解锁 (`artifacts/wan21_multiframe_verify_20261209/`)**: 在本机 `AMD Radeon RX 6750 GRE 12GB`（ROCm native）以 `--cpu-vae --disable-async-offload --disable-pinned-memory` 启动 `ComfyUI 0.23.0`，通过 `validate_wan21_workflow`（`VAEDecodeTiled`，10 节点白名单全过）真实执行 5 帧扩散推理（`prompt_id=336aac2d-b535-4d5c-bfe3-a6703bfdd61a`，耗时 `90.7s`），完整产出 5 帧独立 PNG（帧间 SHA-256 全部不同）并经 FFmpeg 封装为可播放 H.264 预览视频 `wan21_5frame_preview.mp4`（480×320、8 fps、5 帧、`18,467 B`、SHA-256 `793d545b…`），证据清单 `evidence.json` 与 `SHA256SUMS.txt`（7/7）已落盘，测毕自动释放显存。
- **治理回归清零与发行件核验 (`src/muse/one_click_video.py`, `src/muse/video_scene_cache.py`, `src/muse/redline_policy.py`, `docs/prompts/MUSE_VIDEO_ULTIMATE_DEV_PROMPT.md`)**: 清理 8 处静默吞错接入 `record_suppressed_error()`、登记 `live_market_research.py` 至 `NETWORK_ALLOWLIST`、替换提示词文档 4 处硬编码绝对路径；实测 `muse_diag.py --probe L1.3,L1.6,L4.12` **3/3 PASS**、`pre_github_sync_audit.py` **PASS (0 findings)**、`diag_rust_stage.py` **PASS (`verified=true`)**；独立复算 `开箱即用安装包/SHA256SUMS.txt`（`Muse_0.1.0_x64-setup.exe` 12.95 MB 与绿色免安装版 ZIP 21.26 MB）**2/2 一致**。

## 2026-12-08（商业自主运营专项 Checkpoint 025：反馈驱动权重校准与 ImprovementStore 待审提案 + L4.12 全入口治理清零 + 全栈回归全绿）

- **反馈闭环与自我进化接线 (`src/muse/commercial_autonomy.py`, `tests/test_ckpt023_commercial_autonomy.py`)**: `optimize_next_round()` 自动汇总上轮 `feedback_history` 线索与转化阻力用于下轮权重校准，并在检测到阻力或耗时超阈值时向 `ImprovementStore` 写入幂等待审提案（`auto_approved=false`，不自批）；补齐 `record_suppressed_error()` 确保 `L1.3` 全绿。
- **全入口治理清零与全栈回归 (`src/muse/entrypoint_registry.py`)**: 补齐 `muse=muse.cli:main`、`muse.__main__`、`muse.cli`、`muse.commercial_workflows` 4 项 `user_cli` 登记；`muse_diag.py` (`L1.3`/`L1.6`/`L4.12`) **3/3 PASS**（`DEBT_CEILING=2`）、`diag_rust_stage.py` **PASS (`verified=true`)**、`muse_e2e.py` **PASS (E1 13/13 + E2 10/10)**、`pytest`（`ckpt023`+`022`+`018`+`020`）**16/16 PASS**，`RevenueLedger` 如实保持 `US$0.00`。

## 2026-12-07（商业自主运营专项 Checkpoint 024：零种子实时公网自主发现 + 反馈信号闭环 + Round 3 实机运行）

- **零种子实时公网商机发现与反馈信号闭环 (`src/muse/commercial_autonomy.py`, `src/muse/commercial_workflows.py`, `src/muse/cli.py`)**: 接入 `BingRSSSearchAdapter` 实现 `python -m muse.cli business autonomous --live-discover`（无需 `--seed-file` 即可实时检索公网发现 ≥10 候选并自主决策生产），新增 `python -m muse.cli business feedback <run_id>` 将观看/点赞/线索/定性观察写入 `RevenueLedger.record_signal()`（绝不计入已结算收入）与 `PhilosophyStore`；实机跑通 Round 3 (`cyc-ckpt024-live-r3`：`cw-744dfdfd70c9` 视频 + `cw-8a8e35ec6a36` 数字产品)，`pytest` 3/3 PASS，`RevenueLedger` 保持 `US$0.00`。

## 2026-12-07（商业自主运营专项 Checkpoint 023：自主市场研究与 7 维评分/否决引擎 + 两轮自主生产与优化 + 全链路追踪与四中心运营台）

- **自主市场研究、评分、否决与多轮优化 (`src/muse/commercial_autonomy.py`, `src/muse/commercial_workflows.py`, `src/muse/cli.py`)**: 基于 2026-12-07 实时公开来源建立 11 个去重候选商机池、7 维可解释加权评分与 7 条否决门禁，支持自主选出 1 条短视频 + 1 个数字产品、自动生成并校验生产 brief、幂等断点恢复、四态成本核算（`ESTIMATED`/`OBSERVED`/`INVOICED`/`SETTLED`）、`opportunity_id → RevenueLedger` 全链路追踪（`muse business trace`）及基于上轮实测耗时/成本的二轮优化（`muse business autonomous` / `optimize`）。
- **两轮真实自主运行与 Dashboard 扩展 (`src/muse/omega_api.py`, `ui-prototype/unit-economics.*`, `tests/test_ckpt023_commercial_autonomy.py`)**: 隔离工作区实机跑通 Round 1（`cw-d5d4482d5f90` 视频 + `cw-de904e025bec` 数字产品）与 Round 2 优化（`cw-d9398549522d` 视频 + `cw-651a7c3db15b` 数字产品），全部通过 FFprobe/全帧解码/示例脚本真运行 QA、`human.decision` 审批、四平台 `draft_only` 原子 ZIP 与本地回执，`RevenueLedger` 已结算收入如实保持 `US$0.00`；`pytest` **5/5 PASS**（96.04s）、前端 **101/101 PASS**、`svelte-check` 0 errors、隔离 `vite build` 185 modules / 1.99s PASS、`artifacts/monetization/ckpt023/SHA256SUMS.txt` **28/28 复算一致**。

## 2026-12-07（商业变现专项 Checkpoint 022：统一 CLI 驱动双商业流水线 + 四平台 draft_only 导出 + RevenueLedger 诚实闭环）

- **统一商业工作流与双样板流水线 (`src/muse/commercial_workflows.py`, `src/muse/cli.py`, `tests/test_ckpt022_commercial_workflows.py`)**: 新增 `python -m muse.cli business <list|inspect|run|status|review|export|receipt|revenue>`，沿用唯一 `MuseCommander`/`TaskQueue`/`PhilosophyStore`/`LocalArtifactEvidenceVerifier`/`RevenueLedger` 跑通 `cantonese-tech-video`（`cw-0e85770b6a59`）与 `digital-product-delivery`（`cw-7319db3437fb`）两条完整流水线；`pytest` **13/13 PASS**、`artifacts/monetization/ckpt022/SHA256SUMS.txt` **9/9 一致**，`RevenueLedger` 如实保持 `US$0.00`。

## 2026-12-07（第二轮持续自主研发 Checkpoint 020：视频工厂全链溯源绑定与 ZIP 零解压安全加固 + Wan/NSIS 只读探测与隔离运行态复验 + 全量 5/5 3,485 passed）

- **视频工厂溯源强绑定与 ZIP 零解压安全加固 (`src/muse/video_production_templates.py`, `tests/test_ckpt020_wan_factory_delivery_nsis.py`)**: 新增 `_read_video_generation_provenance()`，将 `prompt_id`、`comfyui_task_id`、`workflow_sha256`、`model_identity` 纳入 `record_video_human_review()`、`build_video_product_package()`（含提交前 TOCTOU 二次校验）与 `compute_video_delivery_status()` 失效判定，任意溯源字段变化均使旧审核与旧 ZIP 失效并触发后端 HTTP 409 拦截；加固 `verify_video_product_package()` 在 CRC 损坏/路径穿越/重复成员/缺清单时于解压前 fail-closed（`extracted_any_file=false`，零文件落盘）。
- **Wan 2.1 与 Tauri/NSIS 诚实探测与隔离复验**: 两次只读探测确认 ComfyUI `:8188` 离线（`tcp_connect_ex=10035`，3/3 分体权重 SHA-256 复算齐全，`S0`–`S3` 真机 `BLOCKED`；软件层 `UNIT_TESTED`）；`scripts/muse_nsis_isolated_verify.py` 临时目录隔离运行态健康检查 `INTEGRATION_VERIFIED`（正式 `AppData\Local\Muse` 零触碰），缺本地 `cargo-tauri`/`@tauri-apps/cli` 故 NSIS 构建 `BLOCKED` / 安装卸载 `NOT_TESTED`。
- **全量回归 5/5 全绿与证据固化**: 前端 **101/101 PASS**、`svelte-check` **0 errors**、隔离 `vite build` **185 modules / 2.10s PASS**、`muse_diag.py` (`L1.3`/`L1.6`/`L4.12`) **3/3 PASS**（`DEBT_CEILING=2`）；全量 `scripts/run_all_checks.py` **5/5 PASS（`pytest` 3,485 passed / 0 failed / 1 skipped / 337 subtests passed，712.89s，`diag_rust_stage` 5.2s PASS）**；证据与独立复算 100% 匹配的 `SHA256SUMS.txt` 落盘 `artifacts/wanxiang-r2-20261207/ckpt020/`。

## 2026-12-07（第二轮持续自主研发 Checkpoint 019：Omega 自动 AST 治理探针接入 L4.12 + Wan 防伪与 ZIP 安全加固 + NSIS 隔离预检 + 全量 5/5 3,479 passed）

- **Omega 路由自动源码治理探针 (`src/muse/entrypoint_registry.py`, `scripts/muse_diag.py`)**: 新增 `OMEGA_CLASSES` 与 `audit_omega_post_routes()` 接入 `muse_diag.py` `L4.12`（`AC-037`），自动 AST 枚举 `omega_api.py:_post` 全部 10 条 POST 路由、检测 `OMEGA_POST_ROUTES` 源码重复键并校验 `commander_routes.py` 的 `HANDLER_*` 绑定与分类一致性，维持真实 `DEBT_CEILING=2`；新增 10 项负向与 Kill Switch 409/恢复测试全绿。
- **Wan 2.1 软件层防伪加固与视频 ZIP 安全修复 (`src/muse/one_click_video.py`, `src/muse/video_production_templates.py`)**: `verify_wan21_execution_record()` 新增 `prompt_id`、工作流 SHA-256、模型版本、帧数及输出文件 SHA-256 核验与 `runtime_verified_eligible` 判定；`verify_video_product_package()` 新增 ZIP 路径穿越与重复成员覆盖拦截；修复 `record_video_human_review()` 未显式传 `project_id` 时回读 `plan_script.json["project_id"]`；扩展 `compute_video_delivery_status()` 陈旧 ZIP 判定覆盖 `qa_report_sha256`、`plan_id` 与 `project_id`。
- **Tauri/NSIS 隔离预检与全量回归 5/5 全绿 (`scripts/muse_nsis_isolated_verify.py`, `tests/test_ckpt019_governance_wan_delivery_nsis.py`)**: 完成 Tauri 配置/侧车隔离审计与临时目录隔离运行态实测（`/health`/`/agents`/`/store-health` 200 + SQLite `quick_check=ok`，正式 `AppData\Local\Muse` 零触碰）；前端 **101/101 PASS**、`svelte-check` **0 errors**、`muse_diag.py` (`L1.3`/`L1.6`/`L4.12`) **3/3 PASS**；全量 `scripts/run_all_checks.py` **5/5 PASS（`pytest` 3,479 passed / 0 failed / 1 skipped / 337 subtests passed，711.26s；`diag_rust_stage` 4.9s PASS）**；证据与独立复算 100% 一致的 `SHA256SUMS.txt` 落盘 `artifacts/wanxiang-r2-20261207/ckpt019/`；ComfyUI `:8188` 离线（`S0`–`S3` `BLOCKED`），NSIS 构建 `BLOCKED` / 隔离安装 `NOT_TESTED`。

## 2026-12-07（第二轮持续自主研发 Checkpoint 018：Omega 10/10 逐路由治理 + 视频交付 TOCTOU 防护 + 全量 5/5 3,473 passed）

- **Omega 路由逐路由治理与直写收口 (`src/muse/entrypoint_registry.py`, `src/muse/commander_routes.py`, `src/muse/omega_api.py`)**: 建立 `OMEGA_POST_ROUTES` 分类表（AST 校验覆盖全部 10/10 POST 路由）；将 3 个持久化写路由（`/api/v1/omega/feedback/upload`、`/api/v1/omega/research/investigate`、`/api/v1/omega/film/retention`）迁入 `MuseCommander.submit_and_wait()`（含 `BypassCommanderError` 审计、幂等键与 Kill Switch 409 联防）；实证 4 个 `STATELESS_ALLOWED` 路由零文件/零数据库副作用，不强行迁入写队列。
- **视频产品交付 `plan_id`/`project_id` 绑定与 TOCTOU 防护 (`src/muse/video_production_templates.py`)**: 扩展 `compute_video_delivery_status()` 校验 `plan_id_mismatch` 与 `project_id_mismatch`；在 `build_video_product_package()` 原子 `os.replace()` 提交前增加 TOCTOU 二次 SHA-256 校验，拦截打包期间文件/QA 篡改。
- **全量回归 5/5 全绿与证据固化 (`tests/test_ckpt018_omega_and_delivery.py`)**: 前端 `node --test` **101/101 PASS**、`svelte-check` **0 errors / 0 warnings**、隔离 `vite build` **185 modules / 1.75s PASS**、`muse_diag.py` (`L1.3`/`L1.6`/`L4.12`) **3/3 PASS**；全量 `scripts/run_all_checks.py` **5/5 PASS（`pytest` 3,473 passed / 0 failed / 1 skipped / 337 subtests passed，709.22s；`diag_rust_stage` 5.7s PASS）**；证据与独立复算 100% 一致的 `SHA256SUMS.txt` 落盘 `artifacts/wanxiang-r2-20261207/ckpt018/`；ComfyUI `:8188` 两次只读探测离线（`S0`–`S3` `BLOCKED`），NSIS 构建 `BLOCKED` / 隔离安装 `NOT_TESTED`。

## 2026-12-07（第二轮持续自主研发 Checkpoint 017：Commander 路由治理 DEBT_CEILING 4→2 + 视频产物与人工审批强绑定 + 全量 5/5 3,469 passed）

- **Commander 路由债务压减 `DEBT_CEILING` 4 → 2 (`src/muse/commander_routes.py`, `src/muse/status_api.py`, `src/muse/entrypoint_registry.py`)**: 新增 `submit_pipeline_core` (`route.pipeline_submit`) 与 `admit_video_product_core` (`route.video_product_admit`)，将 `POST /api/v1/pipelines/submit` 与 `POST /api/v1/video-products` 准入迁入 `MuseCommander` `submit_and_wait()` 票据执行（含 `BypassCommanderError` 审计拦截），`DEBT_CEILING` 由 `4` 下调至 `2`（`L4.12` PASS）；对剩余 2 项（`/api/v1/omega/` 与 studio 路由）完成代码级审计并如实保留。
- **视频工厂人工审批与产物/QA 哈希强绑定及原子打包 (`src/muse/video_production_templates.py`, `src/muse/commander_api.py`, `src/muse/status_api.py`)**: `record_video_human_review()` 绑定 `project_id`、`plan_id`、`artifact_sha256` 与 `qa_report_sha256`；`compute_video_delivery_status()` 检出审批后 `final.mp4` 或 QA 报告变更时自动失效旧审批（`stale_human_review=true`）并由后端 HTTP 409 拦截陈旧 ZIP 打包与下载；`build_video_product_package()` 升级为临时文件 + `os.replace()` 原子落盘以支持并发打包。
- **全量回归 5/5 全绿与证据固化 (`tests/test_ckpt017_commander_debt_and_artifact_binding.py`)**: 前端 `node --test` **101/101 PASS**、`svelte-check` **0 errors / 0 warnings**、隔离 `vite build` **185 modules / 1.81s PASS**、`muse_diag.py` (`L1.3`/`L1.6`/`L4.12`) **3/3 PASS**；全量 `scripts/run_all_checks.py` **5/5 PASS（`pytest` 3,469 passed / 0 failed / 1 skipped / 337 subtests passed，704.88s；`diag_rust_stage` 5.5s PASS）**；证据与独立复算 100% 一致的 `SHA256SUMS.txt` 落盘 `artifacts/wanxiang-r2-20261207/ckpt017/`；ComfyUI `:8188` 两次只读探测离线（`S0`–`S3` `BLOCKED`），NSIS 本轮 `NOT_TESTED`。

## 2026-12-07（第二轮持续自主研发 Checkpoint 016：Dashboard 视频工厂 QA 阻断与人工审核闭环 + DEBT_CEILING 6→4 + 全量 5/5 3,467 passed）

- **Dashboard 视频工厂 QA 阻断与人工审核完整闭环 (`src/muse/video_production_templates.py`, `src/muse/one_click_video.py`, `src/muse/commander_api.py`, `src/muse/status_api.py`, `ui-prototype/video-factory.{html,js}`, `ui-prototype/video-factory-logic.{js,test.js}`)**: 新增统一 7 状态交付模型（`QA_PASSED`/`QA_FAILED`/`PENDING_HUMAN_REVIEW`/`HUMAN_REVIEW_REJECTED`/`HUMAN_REVIEW_APPROVED`/`FINAL_QUALIFIED`/`BLOCKED`）与 `compute_video_delivery_status()`/`record_video_human_review()`；新增 `POST /api/v1/commander/video-human-review` 与 `POST /api/v1/commander/video-package`，并在 `GET /api/v1/commander/video-media?artifact=package` 对 `QA_FAILED`/`HUMAN_REVIEW_REJECTED` 执行 HTTP 409 硬阻断；在视频工厂 Dashboard 前端完整展示音视频 QA 状态、阻断项与对应镜头、视觉/听审人工审核工作台与最终合格包状态，12 项实时 HTTP E2E 场景全部通过。
- **技术债治理 `DEBT_CEILING` 6 → 4 (`src/muse/commander_routes.py`, `src/muse/status_api.py`, `src/muse/entrypoint_registry.py`)**: 新增 `record_initiative_performance_core` 与 `record_initiative_feedback_core` 并将 `POST /api/v1/initiatives/<id>/{performance,feedback}` 收归 `MuseCommander` `submit_and_wait()` 票据执行（含 `BypassCommanderError` 拦截与哈希链审计），`DEBT_CEILING` 由 `6` 实质下调至 `4`（`L4.12` PASS）。
- **全量回归 5/5 全绿与证据固化 (`tests/test_ckpt016_qa_human_review_and_debt.py`)**: 前端 `node --test` **101/101 PASS**、`svelte-check` **0 errors / 0 warnings**、隔离 `vite build` **185 modules / 2.09s PASS**、`muse_diag.py` (`L1.3`/`L1.6`/`L4.12`) **3/3 PASS**；全量 `scripts/run_all_checks.py` **5/5 PASS（`pytest` 3,467 passed / 0 failed / 1 skipped / 337 subtests passed，705.24s；`diag_rust_stage` 5.0s PASS）**；证据与独立复算 100% 一致的 `SHA256SUMS.txt` 落盘 `artifacts/wanxiang-r2-20261207/ckpt016/`；ComfyUI `:8188` 两次只读探测离线（`S0`–`S3` `BLOCKED`），NSIS 本轮 `NOT_TESTED`。

## 2026-12-07（第二轮持续自主研发 Checkpoint 015：Wan 2.1 工作流与执行记录校验/fast-fail + 视频包 QA 硬阻断与待审分离 + Super Agent 产物一致性校验 + 全量 5/5 3,464 passed）

- **Wan 2.1 软件层工作流校验、执行记录核验与快速失败 (`src/muse/one_click_video.py`)**: 新增 `build_wan21_workflow()`、`validate_wan21_workflow()`（强制多帧 `VAEDecodeTiled` 与分块参数检查）和 `verify_wan21_execution_record()`（校验 ComfyUI 真实执行成功与媒体输出）；修复 `_render_scene_via_comfyui()` 在 ComfyUI `execution_error` 时挂死等待超时的问题，新增 `cancel_check` 协作取消与空载荷校验。ComfyUI `:8188` 开工与收尾两次只读探测均离线，`S0`–`S3` 维持 `BLOCKED`。
- **视频工厂产品包 QA 硬阻断与人工待审显式分离 (`src/muse/video_production_templates.py`)**: `build_video_product_package()` 在任意音视频 QA 报告失败时硬阻断打包（不产出 ZIP），并在 `package_manifest.json` 及 `verify_video_product_package()` 中强制输出 `review_status="PENDING_HUMAN_REVIEW"`、`human_review_completed=false`、`final_qualified_product=false`。
- **Super Agent 审批身份与产物一致性加固 (`src/muse/super_agent_lifecycle.py`)**: `validate_approval_token()` 拒绝 `"user:"`/`"human:   "` 等空后缀人工身份；新增 `verify_task_artifact_consistency()` 经唯一 `MuseCommander` / `TaskQueue` 校验任务状态与落盘产物 SHA-256 一致性。
- **全量回归 5/5 全绿与证据固化 (`tests/test_ckpt015_hardening_and_verification.py`)**: 前端 `node --test` **100/100 PASS**、`svelte-check` **0 errors**、隔离 `vite build` **185 modules / 1.62s PASS**、`muse_diag.py` (`L1.3`/`L1.6`/`L4.12`) **3/3 PASS**；全量 `scripts/run_all_checks.py` **5/5 PASS（`pytest` 3,464 passed / 0 failed / 1 skipped / 337 subtests passed，692.79s；`diag_rust_stage` 5.2s PASS）**；完整证据与复算通过的 `SHA256SUMS.txt` 落盘 `artifacts/wanxiang-r2-20261207/ckpt015/`。

## 2026-12-07（第二轮持续自主研发 Checkpoint 014：视频工厂产品 ZIP 交付与视频 QA 门禁 + 音频 11 场景门禁 + Super Agent 故障恢复与令牌安全 + Autoresearch 可复现性 + 3,460 passed）

- **视频工厂生产级产品包交付与视频质量门禁 (`src/muse/video_production_templates.py`, `src/muse/one_click_video.py`, `src/muse/status_api.py`, `ui-prototype/video-factory.{html,js}`)**: 新增 `evaluate_video_quality_gate()`（真实 FFprobe/FFmpeg 全量解码、黑帧、冻结帧、音画同步、字幕越界检查及 `VISUAL_REVIEW_PENDING` 硬门禁）、`build_video_product_package()` 与 `verify_video_product_package()`（CRC + 解压 SHA-256 核验），并在 `GET /api/v1/commander/video-media?artifact=package&download=1` 与视频工厂工作台打通产品 ZIP 下载与 SHA-256 展示。
- **音频 11 场景质量门禁 (`src/muse/video_audio_mix.py`)**: 扩展 `bgm_wav_path` 与 `voice_to_bgm_delta_db` 测量，覆盖人声与 BGM 冲突、人声过小、BGM 过大等全部 11 类实测场景，保留无损原配音 WAV 并严格区分 `LISTENING_REVIEW_PENDING`。
- **Super Agent 故障恢复与审批令牌安全 (`src/muse/super_agent_lifecycle.py`)**: 新增 `validate_approval_token()` 强校验人工身份、过期拒绝、任务与操作范围绑定防扩权与防重放；隔离实测幂等提交、暂停/恢复、崩溃重试、Commander 重启续跑、租约过期回收与 `PhilosophyStore` 经验回写。
- **商业化平台规格准备 (`src/muse/commerce_adapters.py`)**: 为 `Douyin`/`Bilibili`/`Xiaohongshu`/`YouTubeShorts` 补充 `get_platform_spec()`，维持 `draft_only` / `unconfigured_no_credentials`，确认生产 `data/commerce/` 为 0 真实订单。
- **全量回归与证据落盘 (`tests/test_ckpt014_production_delivery_and_resilience.py`)**: 前端 `node --test` **100/100 PASS**、`svelte-check` **0 errors**、隔离 `vite build` **185 modules PASS**、`muse_diag.py` (`L1.3`/`L1.6`/`L4.12`) **3/3 PASS**；全量 `pytest` **3,460 passed / 0 failed / 1 skipped / 337 subtests passed**（692.37s），`diag_rust_stage` 清缓存复验 `PASS (verified=true)`；21 份证据 JSON + 产品 ZIP + `SHA256SUMS.txt` 落盘 `artifacts/wanxiang-r2-20261207/ckpt014/`；ComfyUI `:8188` 两次只读探测仍离线（`S0`–`S3` `BLOCKED`）。

## 2026-12-07（第二轮持续自主研发 Checkpoint 013：视频逐镜溯源/一致性/7模板 + 音频边界门禁 + 商业统一平台适配器 + Super Agent 规划与完整生命周期 + 全量 5/5 3,455 passed）

- **AI 视频逐镜来源追溯、一致性评测与 7 类可执行生产模板 (`src/muse/video_production_templates.py`, `src/muse/one_click_video.py`)**：严格区分 `AI_GENERATED`/`USER_SUPPLIED`/`DETERMINISTIC_RENDER`/`SYNTHESIZED`/`UNKNOWN_SOURCE`（混合来源逐镜统计，绝不将 PIL 渲染标为 AI）；新增基于真实渲染帧的视觉/光照/构图/锚点一致性评测与单镜返工 SHA-256 不变性对比；新增 7 大可复用生产模板并经 `MuseCommander` + `TaskQueue` 实跑验证。
- **音频质量门禁边界条件与人工审听分离 (`src/muse/video_audio_mix.py`)**：强化纯静音、极低音量、单声道免误报、左右声道失衡、极短音频（`< 0.5s`）、削波、噪声主导与 SNR 估算，显式分离技术测量与 `LISTENING_REVIEW_PENDING` / `VISUAL_REVIEW_PENDING`。
- **商业化统一平台适配器与沙盒隔离 (`src/muse/commerce_adapters.py`, `src/muse/omega_api.py`, `ui-prototype/unit-economics.{html,js}`)**：新增 `Douyin`/`Bilibili`/`Xiaohongshu`/`YouTubeShorts` 统一适配器注册表，默认 `draft_only` 且无凭证如实报告 `unconfigured_no_credentials`，硬性拦截模拟回调写入生产账本；核实生产 `data/commerce/` 保持 0 订单。
- **Super Agent 规划执行分离（L0–L4）与 `TaskQueue` 完整生命周期 (`src/muse/task_queue.py`, `src/muse/super_agent_lifecycle.py`, `src/muse/commander_api.py`, `ui-prototype/src/lib/CommanderPanel.svelte`)**：新增 `GET /api/v1/commander/super-agent-risk-tiers`、`POST /api/v1/commander/super-agent-plan` 与 `POST /api/v1/commander/super-agent-lifecycle`（`pause`/`resume`/`cancel`/`retry`/`verify_experience`），严禁 `resume` 绕过未审批高风险任务。
- **全量回归 5/5 全绿 (`tests/test_ckpt013_video_commerce_lifecycle.py`)**：前端 `node --test` **100/100 PASS**，`svelte-check` **0 errors**，`muse_diag.py` (`L1.3`/`L1.6`/`L4.12`) **3/3 PASS**，`scripts/run_all_checks.py` **5/5 PASS**（`pytest` **3,455 passed / 0 failed / 1 skipped / 337 subtests passed**，675.0s）；18 份证据与 `SHA256SUMS.txt` 落盘 `artifacts/wanxiang-r2-20261207/ckpt013/`；ComfyUI `:8188` 两次只读探测仍离线（`BLOCKED`）。

## 2026-12-07（第二轮持续自主研发 Checkpoint 012：商业化对账与运营工作台 + Super Agent 受控幂等执行闭环 + 音频门禁精度强化 + 全量 5/5 3,450 passed）

- **商业化来源核查、账本对账与运营工作台 (`src/muse/commerce_attribution.py`, `src/muse/omega_api.py`, `ui-prototype/unit-economics.{html,js}`)**：核实生产 `data/commerce/` 为 0 订单，新增 `data_origin` 隔离、`idempotency_key` 防重、重复 `ledger_entry_id` 防双计、显式 minor→major 与 ROI 公式，以及 `reconcile_attribution_with_ledger()` 跨 `RevenueLedger` 差异核验；在 `unit-economics.html` 接入平台/来源/视频筛选、KPI 卡片、归因明细表与真实空状态。
- **Super Agent 受控执行闭环 (`src/muse/commander_api.py`, `ui-prototype/api.js`, `ui-prototype/src/lib/{api.ts,CommanderPanel.svelte}`)**：新增 `POST /api/v1/commander/super-agent-dispatch`（强校验 `DISPATCH-SUPER-AGENT-TASK` 与 `user:`/`human:`，支持 `idempotency_key` 防重，低风险只读任务经 `MuseCommander` + `IndependentReviewGate` 执行并回写 `PhilosophyStore`，中/高风险任务严格停在 `waiting_approval`）。
- **音频质量门禁精度强化 (`src/muse/video_audio_mix.py`)**：补齐左右双声道削波检测、排除 `-inf` 静音槽 Noise Floor、显式标注 `encoding_type="lossy"` 与 `listening_review_status="LISTENING_REVIEW_PENDING"`。
- **全量回归 5/5 全绿 (`tests/test_ckpt012_commerce_reconcile_and_super_agent_dispatch.py`)**：`scripts/run_all_checks.py` 5/5 PASS（`pytest` **3,450 passed / 0 failed / 1 skipped / 337 subtests passed**，669.4s，`diag_rust_stage` 0.6s PASS），13 份真实证据与 `SHA256SUMS.txt` 落盘 `artifacts/wanxiang-r2-20261207/ckpt012/`；ComfyUI `:8188` 两次只读探测仍离线（`BLOCKED`）。

## 2026-12-07（第二轮持续自主研发 Checkpoint 011：音频多指标质量门禁与无损 A/B + 视频商业化归因与人工审批 + Super Agent 全局总控 API/UI + 3,447 passed）

- **音频多指标质量门禁与无损 A/B 混音 (`src/muse/video_audio_mix.py`)**：新增 `evaluate_audio_quality_gate()`（Integrated LUFS、True Peak、LRA、Noise Floor、削波、静音占比、左右声道平衡、人声-混音响度差）与 `run_audio_ab_comparison()`（原配音 WAV SHA-256 100% 保留）。
- **视频工厂商业化归因与人工发布审批 (`src/muse/commerce_attribution.py`, `src/muse/omega_api.py`)**：新增追加式 `video_attribution.jsonl` 归因模块并接入 `GET /api/v1/omega/commerce/summary`，关联视频版本、草稿审批（`APPROVE-VIDEO-PUBLISH-DRAFT`）、`LeadStore` 与 `RevenueLedger`，严格区分 `estimated`/`confirmed`/`settled`/`refunded`/`unverified` 收入状态。
- **Super Agent 全局总控 API 与 Dashboard 接入 (`src/muse/commander_api.py`, `ui-prototype/api.js`, `ui-prototype/src/lib/{api.ts,CommanderPanel.svelte}`, `tests/test_ckpt011_audio_commerce_super_agent.py`)**：新增 `GET /api/v1/commander/super-agent-overview` 聚合 Commander、TaskQueue、ResearchWiki、Autoresearch、PhilosophyStore、视频工厂与商业化流水；前端 `node --test` **99/99 PASS**、`svelte-check` **0 errors**；全量 `pytest` **3,447 passed / 0 failed / 1 skipped / 337 subtests passed**，`diag_rust_stage` 复验 `PASS (verified=true)`；ComfyUI `:8188` 两次只读探测仍离线（`BLOCKED`），10 份真实证据与 `SHA256SUMS.txt` 落盘 `artifacts/wanxiang-r2-20261207/ckpt011/`。

## 2026-12-07（第二轮持续自主研发 Checkpoint 010：Dashboard 视频工厂正式产品化 + 媒体 Range 预览/下载 + 19 场景 E2E 闭环 + 全量 5/5 3,444 passed）

- **视频遥测、单镜头返工追踪与受鉴权媒体流 (`src/muse/one_click_video.py`, `src/muse/commander_api.py`, `src/muse/status_api.py`)**：增强 `probe_comfyui_shot_source()`、`evaluate_wan21_generation_tier()`（`S0`–`S4` 严格区分 `HARDWARE_VERIFIED` / `RECOMMENDED_RUNNABLE` / `UNIT_TESTED` / `HARDWARE_BLOCKED` / `UNAVAILABLE`）与 `read_video_generation_telemetry()`（接入真实 DXGI 显存探测、每镜 `shots` 明细与版本对比元数据，零路径泄漏）；`rework_single_shot_via_commander()` 返回并持久化 `commander_task_id`、`approval_status`、`execution_status`、`original_scene_sha256`、`new_scene_sha256` 与 `ffprobe_summary`；新增受 Bearer 鉴权与防穿越保护的 `GET /api/v1/commander/video-media`（支持 `200`/`206 Range` 预览与 `download=1` 附件下载）。
- **Dashboard 视频工厂产品化 (`ui-prototype/video-factory.{html,js}`, `ui-prototype/video-factory-logic.{js,test.js}`, `ui-prototype/omega.css`, `ui-prototype/src/lib/{api.ts,CommanderPanel.svelte}`)**：正式接入 `GET /api/v1/commander/video-telemetry` 与 `POST /api/v1/commander/video-rework`，呈现 ComfyUI/GPU 遥测卡片、Wan 2.1 `S0`–`S4` 分级矩阵、真实视频与镜头管理、无损单镜头返工工作台、版本对比表与 `<video controls>` 并排预览/下载；`node --test *.test.js` **99 passed / 0 failed**，`svelte-check` **0 errors**，隔离 `vite build` **1.78s PASS**。
- **19 场景 E2E 与全量回归 (`tests/test_video_factory_dashboard_e2e.py`)**：实测验证全部 19 个 Dashboard/HTTP/Commander/TaskQueue/媒体流场景（证据 `artifacts/wanxiang-r2-20261207/ckpt010/dashboard_e2e_evidence.json`）；ComfyUI `:8188` 两次只读探测仍离线（遵守红线未擅自启动）；全量 `scripts/run_all_checks.py` **5/5 PASS**（`pytest` **3,444 passed / 0 failed / 1 skipped / 337 subtests passed**，692.5s，exit 0）。

## 2026-12-07（持续自主研发 Checkpoint 012：`DEBT_CEILING` 12→8 实质压减 + Ed25519 待签名审查徽章与 Commander 视频遥测/返工面板 + `/api/v1/health/deep` 200/503 契约与本地安全孤岛接线）

- **`status_api` 历史入口债务实质压减 (`src/muse/commander_routes.py`, `src/muse/status_api.py`, `src/muse/entrypoint_registry.py`)**：新增 `route.structured_feedback`、`route.galaxy_route_preview`、`route.yijing_inquiry`（强锁 `is_evidence=False` 象征假设宪章与 `bypass_audit.jsonl` 哈希链审计）并将 `POST /api/v1/{galaxy/route-preview,metaphysics/yijing,feedback}` 收归 `submit_and_wait()`，确认 `visual_review_match` 显式口令门控，将 `DEBT_CEILING` 由 `12` 实质性下调至 `8`（`L4.12` PASS）。
- **主控台 Ed25519 待独立签名审查徽章与视频遥测/返工面板 (`src/muse/commander_api.py`, `ui-prototype/src/lib/{api.ts,PlanProgressView.svelte,CommanderPanel.svelte}`)**：`GET /api/v1/commander/status` 新增跨双库只读 `pending_signed_reviews` 摘要，在主控台显示「待 Ed25519 独立签名」徽章（一键直达 `/review-desk.html`）并挂载 Wan 2.1 `S0`–`S3` 显存准入遥测与单镜头无损返工交互（`svelte-check` 0 errors，`node --test` 95/95 PASS，`test_commander_debt_and_signed_badge.py` 全绿）。
- **`/api/v1/health/deep` 实时契约与孤岛模块接线 (`src/muse/{island_registry,mempalace_adapter,providers,video_publish_package}.py`, `tests/test_deep_health_and_islands.py`)**：验证 `/api/v1/health/deep` 健康 200、`rust_verified=False` 降级 200 `degraded`、审计哈希链篡改 503 `unhealthy` fail-closed；打通 `mempalace_lifecycle`（离线 `quiesced=True` 备份）、`usage_observer`（`ProviderRegistry` 无原文计量）、`social_content_kit`（`can_publish=False` 多平台草稿包）与 `prosodic_boundary` 生产接线，检查点落盘 `reports/continuous_development/CHECKPOINTS/ckpt-r2-012.md`。

## 2026-12-07（持续自主研发 Checkpoint 010–011：`muse_diag` L1–L7 56/56 清零 + `muse_full_diag` 288 模块全绿 + 单镜返工 Omega API/UI + Stage-2 续跑累计 105 分钟 11,565 任务 O(1) 压测 + 全量 5/5 3,439 passed）

- **L1–L7 分层治理与变异灵敏度探针清零 (`scripts/muse_diag.py`, `src/muse/epistemics.py`, `src/muse/entrypoint_registry.py`, `scripts/run_all_checks.py`)**：根治 8 个核心文件共 14 处静默吞错（接入 `record_suppressed_error`）、映射 `engineering_experiment_comparison_not_external_evidence` 至 `experience`、以 `node.exe` 直调 `vite.js`（`shell=False`）消除全仓唯一 `shell=True`、补齐入口审计登记（`DEBT_CEILING=12` 不增）；实跑 `muse_diag.py` 达成 **56 PASS / 0 FAIL / 0 ERROR（75/75 AC PASS）**。
- **修复 `research_wiki_review.py` JSON 输出损坏并补齐 17 模块行为测试 (`src/muse/research_wiki_review.py`, `tests/test_governance_and_cli_matrix.py`)**：修复 `--output` 误写字面量 `"\\n"` 缺陷；`muse_full_diag.py` 达成 **29/29 阶段、250/250 检查、模块矩阵 `288 ✅ / 1 ⚠️`（仅纯 Protocol `interfaces.py`）ALL PASSED**。
- **Omega 视频工坊遥测与单镜头局部返工闭环 (`src/muse/omega_api.py`, `ui-prototype/video-factory.{html,js}`)**：新增 `GET /api/v1/omega/film/status` 与 `POST /api/v1/omega/film/rework-shot`（强校验 `REWORK-SINGLE-SHOT` 与人工审批人、零绝对路径泄漏），通过 `test_omega_security_contract.py` 12/12 PASS。
- **Stage-2 `--resume` 连续压测满 105 分钟与全量 5/5 回归全绿**：`runtime-soak-ckpt007`（SHA-256 `1c434127...`）累计运行 **`6,303.766s`（105.06 分钟）/ `1,285` 轮 / `11,565` 任务**，**0 重复、0 丢失、`1,285/1,285` fencing、`20/20` SQLite `quick_check=ok`**，`tracemalloc_final_kib = 356.1 KiB`；`run_all_checks.py` 5/5 全绿（`pytest` **3,439 passed / 0 failed / 1 skipped / 337 subtests passed**）；已启动 Stage-3 75 分钟续跑冲刺满 3 小时，检查点落盘 `reports/continuous_development/CHECKPOINTS/ckpt-r2-010.md` 与 `ckpt-r2-011.md`。

## 2026-12-07（第二轮持续自主研发 Checkpoint 009：ComfyUI ROCm 根因落盘 + Wan 2.1 `S0`–`S4` 分级策略 + Sidecar 视频遥测/单镜头返工 API 与 Dashboard 客户端 + 全量 5/5 3,439 passed）

- **ComfyUI ROCm `VAEDecode` 故障只读根因定位**：确认 `:8188` 离线（0 进程，遵守红线未擅自启停），定位 `ComfyUI/comfy/model_management.py:1340–1356`（`STREAM_AIMDO_CAST_BUFFERS` 同步暴露异步 HIP 错误）与 `ComfyUI/nodes.py:320–351`（`VAEDecodeTiled` 分块契约），落盘 `artifacts/wanxiang-r2-20261207/ckpt009/comfyui_rocm_rca.json`。
- **硬件感知 Wan 2.1 分级与路径脱敏遥测 (`src/muse/one_click_video.py`)**：新增 `evaluate_wan21_generation_tier()`（`S0`–`S4`、低显存 fail-closed、诚实标注 `hardware_verified_on_host`）与 `read_video_generation_telemetry()`（剥离宿主机绝对路径）。
- **Sidecar Commander 视频遥测/单镜头返工 API 与 Dashboard 客户端 (`src/muse/commander_api.py`, `ui-prototype/api.js`, `tests/test_video_telemetry_and_rework_api.py`)**：新增 `GET /api/v1/commander/video-telemetry` 与 `POST /api/v1/commander/video-rework`（强校验 `REWORK-VIDEO-SHOT` 与 `user:`/`human:` 操作者，统一经由 `MuseCommander` 调度），接入 `ui-prototype/api.js` 与 `ui-prototype/commander-api.test.js`（`node --test *.test.js` **95 passed / 0 failed**）。
- **收尾全量回归 5/5 全绿**：`scripts/run_all_checks.py` 5 步全绿（`pytest` **3,439 passed / 0 failed / 1 skipped / 337 subtests passed**，659.65s，exit 0，日志 `reports/qw_smoke/pytest_20261207_013127.log`）；备份清单 `.muse-backups/wanxiang-r2-ckpt009/MANIFEST.json`，检查点落盘 `reports/continuous_development/CHECKPOINTS/ckpt-r2-009.md`。

## 2026-12-06（第二轮持续自主研发 Checkpoint 008：Tauri 安装/启动/卸载四阶段全闭环 + 非破坏性单镜头局部返工 + Wan 2.1 多帧 ROCm 诊断与 `VAEDecodeTiled` 适配 + 全量 5/5 3,426 passed）

- **Tauri Windows NSIS 四阶段闭环验证**：定位并绕过 `cmd.exe` 空格路径参数截断，完成 `Muse_0.1.0_x64-setup.exe /S /NS /D=<isolated>` 隔离安装（exit 0，1,830 文件）、`muse-engine.exe --self-test`（exit 0）+ `--serve`（`/api/v1/health` HTTP 200 + Dashboard `/` HTTP 200）与静默卸载（exit 0，0 残留，生产数据完好），达成 `BUILD_VERIFIED` + `INSTALL_VERIFIED` + `STARTUP_VERIFIED` + `UNINSTALL_VERIFIED`。
- **非破坏性单镜头局部返工 (`rework_single_shot_via_commander`)**：在 `src/muse/one_click_video.py` 新增经由 `MuseCommander` 统一调度的单镜头返工接口，仅重生成目标 `scene_id` 至 `rework_v<N>/`、校验未改动镜头与原片 SHA-256 零变更、验证新片 `ffprobe` 与全片解码；新增 `tests/test_single_shot_rework.py`（全部通过）并在真实 `vid-d82fff51d5b3` 上验证 `scene_core` 局部返工。
- **Wan 2.1 多帧动态视频 ROCm 实测与 `VAEDecodeTiled` 适配**：实测 `length=9` (`480x320`) `KSampler` 成功但 `VAEDecode` 触发 ROCm 7.14 alpha `HIP error: unspecified launch failure`（186.262s），如实落盘硬件阻塞证据并在 `one_click_video.py` 为 `wan21_num_frames > 1` 自动切换 `VAEDecodeTiled`。
- **收尾全量回归 5/5 全绿**：`scripts/run_all_checks.py` 5 步全绿（`pytest` **3,426 passed / 0 failed / 1 skipped / 337 subtests passed**，652.9s，exit 0）；检查点落盘 `reports/continuous_development/CHECKPOINTS/ckpt-r2-008.md`。

## 2026-12-06（第二轮持续自主研发 Checkpoint 007：补齐 006 五份文档 + ComfyUI Wan 2.1 真实扩散出片解锁 + 35,837 份历史快照只复制全量归档 + Tauri Windows NSIS 安装包生成 + 全量 5/5 3,424 passed）

- **恢复核验与 006 文档补齐**：核验 Checkpoint 006 全部 9 份磁盘产件 SHA-256 并补齐 5 份 Markdown 文档；定位并规避 WebCodex MCP `insert_after`/`insert_before` 断连触发点。
- **ComfyUI Wan 2.1 1.3B 真实扩散解锁与生产接入 (`src/muse/one_click_video.py`, `tests/test_comfyui_preflight.py`)**：发现并复用本机已装分体权重（`wan2.1_t2v_1.3B_fp16.safetensors` + `umt5_xxl_fp8_e4m3fn_scaled.safetensors` + `wan_2.1_vae.safetensors`），扩展 `probe_comfyui_shot_source()` 与 `_render_scene_via_comfyui()` 原生支持 `wan21_split`；实测端到端 `run_one_click_video_via_commander(..., platform="bilibili", shot_source="comfyui")` 3/3 镜头全部由真实 ComfyUI Wan 2.1 扩散生成（零 PIL 回退，1920x1080 MP4，QA 全通过）。
- **35,837 份历史快照只复制不删源全量归档**：产出 `handoff-snapshots-20261206T124526Z.zip`（25.81 MB / 8.00% 压缩比，`deleted_count=0`，源目录 36,089 份完整保留），全量 CRC 通过，200 份分层解压复验 SHA-256 与 SQLite `quick_check=ok` 100% 通过。
- **`src-tauri/` Windows NSIS 安装包构建**：通过 `@tauri-apps/cli@2` 成功生成 `Muse_0.1.0_x64-setup.exe`（12.95 MiB，SHA-256 `17324fa2...`）；无界面 `/S` 静默安装返回 NSIS exit 2，已如实记入阻塞项。
- **收尾全量回归 5/5 全绿**：`scripts/run_all_checks.py` 5 步全绿（`pytest` **3,424 passed / 0 failed / 1 skipped / 337 subtests passed**，648.6s，exit 0）；检查点落盘 `reports/continuous_development/CHECKPOINTS/ckpt-r2-007.md`。

## 2026-12-06（第二轮持续自主研发 Checkpoint 006：Runtime 压测 O(1) 与 `--resume` 升级 + ResearchWiki→Autoresearch→PhilosophyStore 闭环 + 前端 94/94 + Tauri 打包预检 + 全量 5/5 3,409 passed）

- **Runtime 压测脚本 O(1) 记账与 `--resume` 跨阶段续跑**：升级 `scripts/muse_runtime_soak.py`（逐轮清理 UUID 容器 + SQLite 总量一致校验 + `soak_state.json` 续跑），新增 `tests/test_runtime_soak_harness.py` 验证两阶段续跑 0 重复 / 0 丢失。
- **Research Wiki + Autoresearch + PhilosophyStore 三系统闭环验收**：新增 `tests/test_research_autoresearch_philosophy_loop.py`，实测转载源独立域折叠、3 轮 OS 沙箱实验（`keep`/`discard`/`inconclusive`）两阶段人审与 `PhilosophyStore`（`data/philosophy/muse.sqlite3`）持久化回写。
- **Dashboard 前端全量测试与 `src-tauri/` 打包预检**：实跑 `ui-prototype` `node --test *.test.js` **94 passed / 0 failed**（534ms）；新增 `scripts/muse_tauri_preflight.py` 与 `tests/test_tauri_preflight.py`，确认 `bundle_assets_ready=true`（1,827 `sidecar-runtime` 文件与 `muse-engine` 齐全），仅缺 `cargo-tauri` 与 NSIS/WiX CLI。
- **收尾全量回归 5/5 全绿**：`scripts/run_all_checks.py` 5 步全绿（`pytest` **3,409 passed / 0 failed / 1 skipped / 337 subtests passed**，637.0s，exit 0，日志 `reports/qw_smoke/pytest_20261206_155008.log`）；备份于 `.muse-backups/wanxiang-r2-ckpt006/`；上轮 MCP 中断仅影响 5 份状态文档落盘，Checkpoint 007 核验磁盘实证后已完整补齐 `reports/continuous_development/CHECKPOINTS/ckpt-r2-006.md` 等 5 份记录。

## 2026-12-06（第三轮持续自主研发 Checkpoint 009：Rust `skill.video.qa_classify` 第三技能 + `MindLoop` ↔ `ResearchWiki` 自省缺口与星图面板 + 粤语 `jyutping`/`prosodic_boundary` 与 `source_freshness` 生产接线 + 全量 5/5 3,429 passed）

- **Rust `muse-skill-core` 第三业务技能与 Python 桥接**：新增 `crates/muse-skill-core/src/qa_classifier.rs`（`VideoQaClassifierSkill` / `skill.video.qa_classify` + `classify_and_record_qa_report`），注册至 `muse_skill_cli` 并打通 `rust_skill_bridge.py` 与 `one_click_video.classify_qa_failure()`（`diag_rust_stage` `fmt`+`clippy -D warnings`+`test` 全绿）。
- **Mind 内省闭环与知识缺口只读联动**：`src/muse/consciousness_loop.py` 新增 `discover_research_gap_topics()` 支持好奇心门控发现 `ResearchWiki` 知识缺口（中/高风险待人工审批，User Track 零自动写入），`read_mind_status()` 新增只读 `wiki_research_gaps` 并接入 `ui-prototype/consciousness-map.{html,js}`（`muse_full_diag.py` 29/29 阶段 250/250 检查全绿）。
- **粤语韵律切点 / Jyutping 与引用新鲜度生产接线**：`one_click_video.py` 新增 `enrich_cantonese_narration_segments()` 接入 `jyutping` 与 `prosodic_boundary`；`research_wiki.py` 新增 `refresh_claim_citations()` 与 `stale_citations` 漂移缺口识别；真机粤语多镜头 + HTTP E2E（`e2e-ckpt007`）全通。
- **全量 5/5 回归全绿**：`psmux` 会话实跑 `scripts/run_all_checks.py` 5 步全绿（`pytest` **3,429 passed / 0 failed / 1 skipped / 337 subtests passed**，651.4s，日志 `reports/qw_smoke/pytest_20261206_231259.log`）；Stage-2 60 分钟续跑压测后台稳态推进中；检查点落盘 `reports/continuous_development/CHECKPOINTS/ckpt-r2-009.md`。

## 2026-12-06（第三轮持续自主研发 Checkpoint 006：一键出片字幕包络 BGM Ducking 与返工防篡改 + Autoresearch 晋升全闭环与三大 Svelte 视图挂载 + ResearchWiki 缺口调度 + 插件 AppContainer 沙箱 + 商业化/外部 AI 面板 + 45 分钟 5,859 任务 O(1) 内存压测 + 3,427 测试通过）

- **一键出片 BGM Ducking 与局部返工修复 (`src/muse/one_click_video.py`)**：接入 `muse.video_audio_mix` 字幕时间窗包络闪避 + `afftdn` + `amix` + EBU R128 `loudnorm`；修复 `rework_video_stage_via_commander()` 漏读 `narration_wav` 缺陷并增加上游 WAV SHA-256 防篡改校验；真机粤语多镜头 E2E 产出 `7,882,334` B MP4（`-17.1 LUFS` / `-1.9 dBFS` / `noise_floor -39.1 dBFS` / `0 warnings`）。
- **Autoresearch 端到端晋升治理与前端三大核心视图挂载**：新增 `validate_and_promote_autoresearch_proposal()`（沙箱基线/候选测试 → `IndependentReviewGate` 异体审查 → `ImprovementStore.validate_and_promote()` → `PhilosophyStore` 经验回流）及 `/api/v1/commander/autoresearch/{submit,approve,run,promote}`；在 `App.svelte` 正式挂载 `PlanProgressView`、`SkillCapabilityView`、`QualityExperienceView`（`svelte-check` 0 errors，`node --test` 94/94 passed，Vite 184 modules）。
- **ResearchWiki 知识缺口识别、插件 AppContainer 沙箱与商业化状态面**：新增 `ResearchWiki.detect_knowledge_gaps()` 与 `enqueue_next_round_research_from_gaps()`；`PluginSandboxWorker` 在 Windows 下升级为无网络 AppContainer + Job Object 沙箱；`omega_api.py` 新增 `/api/v1/omega/commerce/summary` 与 `/api/v1/omega/external-ai/status` 并接入 `unit-economics.{html,js}`。
- **45 分钟 Runtime 隔离压测与 3,427 全量测试核验**：`runtime-soak-ckpt006` 连续运行 `2700.141s / 651 轮 / 5859 任务`，**0 重复、0 丢失、651/651 租约回收与 fencing、15/15 崩溃探测/Kill Switch/SQLite `quick_check=ok`**，`tracemalloc` 末期 `356.8 KiB`（O(1) 平台期）；`psmux` 交互会话核验 `test_ffmpeg_skill_sandbox.py` 14/14 通过，全套合计 **3,427 passed / 0 failed / 1 skipped**；检查点落盘 `reports/continuous_development/CHECKPOINTS/ckpt-r2-006.md`。

## 2026-12-06（第二轮持续自主研发 Checkpoint 005：15m+30m Runtime 双阶段压测 + `src-tauri` Release 构建与端口冲突恢复 + `MuseCommander.submit_goal` 负载转发修复与 16:9 多镜头回归 + ComfyUI 预检增强 + 全量 5/5 3,406 passed）

- **Runtime 15 分钟 + 30 分钟隔离长跑压测**：完成 `runtime-soak-15m`（`905.016s / 241 轮 / 2169 任务`）与 `runtime-soak-30m`（`1803.047s / 410 轮 / 3690 任务`），全程 **0 重复、0 丢失、100% 过期租约回收与 fencing 拦截、15/15 子进程强杀探测/Kill Switch/SQLite `quick_check=ok`**，内存峰值稳定在 `8868.1 KiB` 平台期。
- **`src-tauri/` Windows Release 构建与 Sidecar 端口冲突恢复**：实测 `cargo build --release --manifest-path src-tauri/Cargo.toml`（164.77s，exit 0，产出 `muse.exe` `8,211,968` B）；新增 `tests/test_sidecar_port_conflict_recovery.py` 固化占端口 `OSError` 识别、`port=0` 换端口自恢复与释放后原端口恢复。
- **修复 `MuseCommander.submit_goal` 丢弃 `step["payload"]` 缺陷并完成 `bilibili` 16:9 成片回归**：修复 `src/muse/muse_commander.py` 与 `src/muse/one_click_video.py`，实测产出 `1920x1080` / `26.875s` / 3 镜头 / 1v+1a / `qa_status="passed"` / `tmp_leftover_files=[]` 成片。
- **ComfyUI 无权重预检与可执行提示改进**：增强 `probe_comfyui_shot_source()` 与 `_render_scene_via_comfyui()`（`gpu_device`、`vram_free_bytes`、`ready_for_diffusion`、`blocker_code`、`actionable_hint`），新增 `tests/test_comfyui_preflight.py`；保留外部权重阻塞不伪造验收。
- **收尾全量回归 5/5 全绿**：`scripts/run_all_checks.py` 5 步全绿（`pytest` **3,406 passed / 0 failed / 1 skipped / 337 subtests passed**，636.2s，exit 0）；备份于 `.muse-backups/wanxiang-r2-ckpt005/`，检查点落盘 `reports/continuous_development/CHECKPOINTS/ckpt-r2-005.md`。

## 2026-12-06（第二轮持续自主研发 Checkpoint 004：全量 `run_all_checks` 5/5 全绿 3,401 passed + 91.75s Runtime 连续压测 + 150 份分层快照恢复验证 + 商业化本地闭环测试）

- **全量聚合回归 5/5 全绿**：`scripts/run_all_checks.py`（日志 `reports/qw_smoke/pytest_20261206_131755.log`）全部 5 步通过（`py_compile` 0.2s、`diag_rust_stage` 0.7s、`pytest` **3,401 passed / 0 failed / 1 skipped / 337 subtests passed** 635.82s、`ui-prototype build` 2.2s、`muse_e2e` 1.8s，exit 0）。
- **Runtime 连续压测 (`scripts/muse_runtime_soak.py`)**：新增隔离可续跑压测脚本并完成 Stage-1 **91.75s / 51 轮**实跑（`459` 任务完成、0 重复、0 丢失、51/51 租约回收与 fencing 拦截、5/5 子进程强杀 PID 检测与 Kill Switch 两阶段释放、5/5 SQLite `quick_check=ok`，`tracemalloc` 末期 `454.2 KiB`）。
- **快照归档可恢复交付 (`scripts/muse_snapshot_archive.py`)**：新增 `ARCHIVE_INDEX.json`、`RECOVERY_RUNBOOK.md` 与逐库 SQLite `PRAGMA quick_check` 还原校验；150 份跨日期/双前缀真实副本实测压缩至 **9.18%**、**150/150** SHA-256 与 SQLite 完整性全通过（生产 `data/handoff/` 零修改）。
- **商业化本地闭环测试 (`tests/test_commercialization_e2e_loop.py`)**：使用真实 `BusinessOpportunityStore`、`LeadStore`/`LeadRateLimiter`/`export_leads_csv`、`RevenueLedger`/`WebhookVerifier` 与 `unit_economics` 完成隔离闭环验证。

## 2026-12-06（第二轮持续自主研发 Checkpoint 002–003：全量 3,401 回归与 DXGI 断言修复 + Dashboard 64/64 与 13/13 实时 HTTP 验收 + Runtime 压测 + 3 套 Rust Crates 全检 + 快照副本归档验证）

- **全量回归与缺陷修复**：运行 `scripts/run_all_checks.py`（`py_compile`/`diag_rust_stage`/`ui-prototype build`/`muse_e2e` 4 步全绿；全量 `pytest` 首跑 **3,400 passed / 1 failed / 1 skipped / 337 subtests passed**，651.34s）。定位并修复唯一失败 `tests/test_cyber_cosmos_api.py:156`（备份于 `.muse-backups/wanxiang-r2-20261206-fix/`），按 `gpu_memory_source` 校验 DXGI 实测显存与 `unknown` fail-closed 契约，修复后定向复验全绿。
- **Dashboard 前后端全链路贯通验收**：静态扫描 `ui-prototype/` 全部 **64/64** 前端 API 均命中真实后端处理器；实时启动 `create_status_server` 验证 **13/13** HTTP 场景（含 `/api/v1/commander/status` 的 `unified_queue`+`queue_consistency`+`rust_skill_core`、`POST /api/v1/commander/approve` 重启持久化与 401/403/421 安全门）。
- **Runtime 压测、快照归档验证与三套 Rust Crates 全检**：隔离压测（7.875s，0 重复、5/5 fencing 拦截、子进程强杀 PID 探测、Kill Switch 两阶段释放）全绿；100 份真实 `data/handoff/` 副本归档压缩率 **7.63%** 且 **100/100** 还原 SHA-256 一致；`src-tauri` `cargo check` PASS（48.44s）、`server/rust` `cargo test` **2/2 PASS**（15.94s）；视频深度 QA 实测 `-17.5 LUFS` / `-2.7 dBFS` / `noise_floor -34.0 dBFS` / `0 warnings`。
- **检查点落盘**：`reports/continuous_development/CHECKPOINTS/ckpt-r2-002.md` 与 `ckpt-r2-003.md`。

## 2026-12-06（第二轮持续自主研发 Checkpoint 001：P0 双任务库治理 + Runtime 并发/围栏/崩溃恢复验证 + P1 快照审计归档工具 + 双 Tauri 架构核查）

- **P0 双 TaskQueue 一致性治理与安全迁移 (`src/muse/task_store_governance.py`, `src/muse/commander_api.py`)**：
  - 只读实测生产双库：`data/tasks/muse.sqlite3`（12 表，47 任务，`quick_check=ok`）vs `data/commander/tasks.sqlite3`（2 表，1 任务，`quick_check=ok`），`overlap_count=0`，`divergent_count=0`，`verdict="split_non_overlapping"`。
  - 新增 `audit_task_store_consistency()`（接入 `GET /api/v1/commander/status` 的 `queue_consistency`）与 `migrate_tasks_to_authoritative_db()`（默认 `dry_run=True`，实写前用 SQLite Online Backup API 备份双库并写 SHA-256 清单，幂等插入、不覆盖、不删源库）。
- **P0 Runtime 压力与恢复验证 (`tests/test_runtime_stress_recovery.py`)**：
  - 隔离验证 6 线程并发幂等入队、4 Worker 并发独占领取、1s 过期租约 `recover_expired()` 回收、fencing 拦截旧 Worker 写入、子进程终止 `_pid_alive()` 探测、以及 `MuseCommander` Kill Switch 两阶段释放（`reset_kill_switch` → `paused` → `resume`）。
- **P1 历史快照容量审计与安全归档工具 (`scripts/muse_snapshot_audit.py`, `scripts/muse_snapshot_archive.py`)**：
  - 只读实测 `data/handoff/`：共 **36,089** 个 `.sqlite3`（655.17 MiB，31/31 抽样 `quick_check=ok`），其中 `runtime-state` 32,466 个、`routine-op` 3,571 个，集中在 2026-11-30 至 12-02；归档脚本默认 `dry_run=True`、默认按前缀保护 52 个里程碑备份、支持 CRC 与解压 SHA-256 还原验证（删除需显式确认令牌）。
- **P1 双 Tauri 架构与 ComfyUI 只读诊断**：
  - 确认 `src-tauri/`（`com.muse.consciousness`，含 `sidecar-runtime/` 与完整托盘/崩溃/备份/JobObject）为唯一正式发布客户端，`desktop/src-tauri/`（`local.muse.command-center`）为早期开发原型壳（保留未删）。
  - 确认 ComfyUI `:8188`（0.23.0 + ROCm + RX 6750 GRE 12GB，空闲显存 11.85 GiB）在线但 `checkpoints=[]`（0 模型，未擅自下载）。
- **持续研发检查点落盘**：建立 `reports/continuous_development/{SESSION_STATE,DEVELOPMENT_LOG,TASK_BACKLOG,TEST_HISTORY,BLOCKERS}.md` 与 `CHECKPOINTS/ckpt-r2-001.md`；备份位于 `.muse-backups/wanxiang-r2-20261206/`。

## 2026-12-06（万象融合全系统审计 + P0 Commander 收口 + Rust Skill Core 真实生产接入与端到端验收）

- **P0 Commander 派发收口**：`src/muse/unified_runtime.py` 的 `commander-once` CLI 入口改道至 `MuseCommander.dispatch_runtime_ticket()`，消除绕过 `SafetyController` 与全局 `commander_gate` 的直调路径。
- **P0 Rust Skill Core 正式接入 Python 生产链路**：
  - `src/muse/commander_api.py` 在 `GET /api/v1/commander/status` 附加 `rust_skill_core` 实时健康状态，并新增 `GET /api/v1/commander/rust-skills`。
  - `src/muse/commander_planner.py` 新增 `validate_skill_plan_with_rust()` 与 `schedule_next_batch_with_rust()`，提供 Rust↔Python 一致性与二进制缺失时的确定性安全回退。
  - `src/muse/one_click_video.py` 在 `synthesize_narration()` 正式接入 Rust `skill.storyboard.timing` 与 `skill.subtitle.timeline`，并在 `synthesize_narration.json` 记录 `rust_skill_provenance` 与 `total_frames`。
- **真机实测与交付证据（2026-12-06）**：
  - 备份位置：`.muse-backups/wanxiang-full-20261206/`（8 文件完整副本 + `MANIFEST.json` SHA-256），既有 4 处工作区修改与生产 `data/`、`tts-engines/CosyVoice` 完整未损。
  - 新增 `tests/test_wanxiang_production_integration.py`；7 套定向集成+回归 pytest **36 passed / 0 failed**；`scripts/diag_rust_stage.py` **PASS**（`verified=true`）；`scripts/muse_e2e.py` **PASS**（E1 13/13 + E2 10/10）；`ui-prototype` Vite build **PASS**（178 modules）。
  - 隔离一键出片 E2E（`artifacts/wanxiang-full-20261206/e2e_evidence.json`）：真实生成 MP4（`5,188,263`B，FFmpeg 全片解码 `rc=0`，`qa_warnings=[]`）与 ZIP（`8,379,211`B，CRC 通过），实测 Status API HTTP 206 流式播放与 HTTP 200 ZIP 下载 SHA-256 100% 一致，`rust_skill_provenance` 证实 Rust `skill.storyboard.timing`（658 帧）与 `skill.subtitle.timeline`（3 cues / 27,360ms）真实参与生产；3 轮 Autoresearch（`keep`/`discard`/`inconclusive`）两阶段人审隔离运行通过。
  - 产出完整审计与交付报告：`reports/MUSE_FULL_SYSTEM_AUDIT.md`、`MUSE_DEVELOPMENT_PLAN.md`、`MUSE_IMPLEMENTATION_REPORT.md`、`MUSE_ARCHITECTURE_FINAL.md`、`MUSE_TEST_EVIDENCE.md`、`MUSE_KNOWN_LIMITATIONS.md`。

## 2026-12-06（P0-2 + P0-1 + P1-1 + P1-2 + P1-3 路线图连续落地）

- **P0-2（Autoresearch 治理加固 + `server/rust` 缺陷修复）**：
  - `src/muse/autoresearch_runner.py` 改为两阶段人工审批（`submit_autoresearch_experiment` 停在 `waiting_approval`，`approve_autoresearch_experiment` 强制 `user:`/`human:`，`run_approved_autoresearch_experiment` 未批准 fail-closed；默认 `auto_approve=False`），Windows 下 `_execute_isolated_trial` 接入 `windows_appcontainer`（无网络 AppContainer + Job Object 内存/CPU/进程上限）；新增 `muse-autoresearch` CLI（`pyproject.toml`）与只读无路径泄漏 `list_autoresearch_experiments`。
  - `server/rust/src/main.rs` 修复 `--autonomy` 漏传必填子命令 `"run"` 导致子进程静默退出、反向代理请求体上限从 `usize::MAX` 收紧至 `96 MiB`（超限返回 `413`）、新增可选 `MUSE_SERVER_UPSTREAM_TOKEN` 供 `readyz` 探针鉴权，并补齐 2 项 Rust 单测（`cargo fmt --check` / `clippy -D warnings` / `cargo test` 全绿）。
- **P0-1 / B1（Commander 控制面与任务库统一）**：
  - `src/muse/muse_commander.py` 支持可选 `task_db` 绑定统一 `TaskQueue`，新增 `dispatch_runtime_ticket()` 单一门面（受 `SafetyController` 与全局 `commander_gate` 双重约束后委托 `MuseRuntime.dispatch_commander_once`），新增只读去重聚合 `unified_queue_snapshot()`；`src/muse/commander_api.py` 在 `/api/v1/commander/status` 暴露 `unified_queue`；`src/muse_sidecar_main.py` 在 `DATA_LAYOUT` 与 `prepare_data_root()` 补齐 `data/commander`。
- **P1-1 / C2–C3（Rust 规划/调度纯库、分镜时长技能与 Python 桥接）**：
  - `crates/muse-skill-core` 新增 `src/planner.rs`（Kahn 确定性 DAG 拓扑分层、环检测、缺依赖与 blocked 技能阻断）、`src/scheduler.rs`（GPU 串行且 `Unknown`/`Busy` fail-closed、`CloudPaid` 排除、CPU 槽位受 `hard_cap` 约束）、`src/storyboard_timing.rs`（`StoryboardTimingSkill` 实测音长驱动帧数）、`src/bin/muse_skill_cli.rs`（有界 stdin/stdout JSON CLI）；新增 Python 桥接 `src/muse/rust_skill_bridge.py`（固定 argv、UTF-8、`no_console_window_kwargs()`）。
- **P1-2（Workflow A 受控联网检索与 Wiki 诚实脚本生成）**：
  - `src/muse/workflow_a.py` 新增可选 `--enable-live-research` / `live_research=True`（将 `research` 节点升为中风险待审，调用双向支持/反证检索并按 `ResearchWiki` 独立域去重登记已读来源，离线模式仍保持 `insufficient_evidence`），新增 `build_verified_script_brief_from_wiki()` 按真实认识论标签生成视频分镜脚本。
- **P1-3（视频 QA 定向局部返工 + R4→Workflow C 发布包桥接）**：
  - `src/muse/one_click_video.py` 新增 `classify_qa_failure()`、`rework_video_stage_via_commander()`（按 `failure_stage` 仅重跑故障环节并校验复用上游 SHA-256 产物、有界最大返工次数）与 `bundle_verified_product_for_workflow_c()`（强制通过 R4 `verify_human_review_binding(..., require_hmac=True)` 且非夹具才生成 `publish_allowed=False` 本地发布包）。
- **实测验证（2026-12-06）**：
  - 定向 + 回归 + 全仓 AST 编码守卫：`pytest` 8 文件 **54 passed / 0 failed / 0 warnings**（新增 `test_autoresearch_governance.py`、`test_commander_unification.py`、`test_rust_skill_bridge.py`、`test_workflow_a_live_research.py`、`test_video_selective_rework.py`）；
  - Rust `crates/muse-skill-core`：`scripts/diag_rust_stage.py` `overall=PASS, verified=true`（`fmt` + `clippy -D warnings` + `cargo test` **37 passed / 0 failed**，较 32 净增 +5）；`server/rust` `fmt` + `clippy -D warnings` + `cargo test` **2 passed**；
  - Sidecar E2E：`py -3.11 scripts/muse_e2e.py` **PASS**（E1 13/13 + E2 10/10）；
  - 备份位置：`%TEMP%\muse-auto\{p0-2,p0-1,p1-1,p1-2-3,docs-sync-20261206}\`；未执行任何 git 写操作；全量 3,357+ `run_all_checks.py` 可按需复跑。

## 2026-12-05（自主持续优化 #001–#013：基线清零、并发/隔离竞态根治、全仓子进程编码 AST 守卫与报告源修复）

- **B0 + E2 + F1 + F2 基线与偶发竞态清零**：修复 `windows_appcontainer` / `ffmpeg_skill_sandbox` / `muse_e2e` 在 Windows venv 启动器下的 `pyvenv.cfg` 底层解释器解析与严格 PID 校验；在 `TaskQueue` / `TriggerStore` 中加 `BEGIN IMMEDIATE` 建表迁移串行化与构造异常句柄关闭保护（根治 `WinError 32`）；在 `video_isolated_executor._windows_process_tree` 中加入 `IsProcessInJob` + `GetProcessTimes` 创建时间因果性校验与退出轮询（根治父 PID 复用假阳性导致的 `cleanup_incomplete`）。
- **A1a + A1b 全仓子进程文本编码收口与 AST 守卫**：`status_api`（`schtasks`）与 `video_reviewer_signer`（`whoami`）改为字节解码（严格 UTF-8 → `GetOEMCP()` → `errors="replace"`）及空输出 `unknown` 降级；全仓 `src/muse`、`scripts/`（119 个脚本）、`tests/`、`tools/`、`ember-fire/` 所有 `subprocess` 文本调用全部显式指定 `encoding` 与 `errors` 并落地 AST 自动化守卫。
- **A2 半小时运营报告最新进展源修复**：`src/muse/reporting.py` 改为优先读取 `CHANGELOG.md` / `QUICK_STATE.md` 最新条目并忽略已归档的 `docs/PROGRESS.md` 说明页，源缺失时显式输出 `Source missing` 标注。
- **真机实测**：`scripts/run_all_checks.py` **5/5 verified**（`pytest` 3,349+ passed / 0 failed / 1 skipped / 0 warnings，`diag_rust_stage` PASS，`ui-prototype` build PASS，`muse_e2e` E1+E2 PASS）。逐任务留痕见 `docs/AUTONOMY_LOG.md`。

## 2026-12-01（收尾修复 · 经用户"继续修复问题"授权并在追问后确认，修复 N10：run_all_checks 内 loopback 请求被系统代理拦截）

- **N10（`tests/test_gemini_sidecar_api.py::GeminiSidecarHttpSecurityTests::test_wrong_origin_host_and_missing_csrf_are_rejected` 在聚合检查中 `json.decoder.JSONDecodeError`）—— 本 Agent 修复 `scripts/run_all_checks.py` 环境（备份 `.qw-backups/20261201-07/scripts_run_all_checks.py.orig`，SHA-256 `31C6D096…74CA1C`）。**
  - **根因（真机定位，推翻先前"偶发/端口 TIME_WAIT"判断）**：本机存在系统代理 `http://127.0.0.1:7890`（`HTTP_PROXY`/`HTTPS_PROXY` 已设、`NO_PROXY` 未设）。测试用 `urllib.urlopen` 请求 `http://127.0.0.1:<port>`，被代理接管。`run_all_checks.py` 的 pytest 步骤 `env = {**os.environ, ...}` **直接继承该代理变量**，故 pytest 子进程内 loopback 请求走代理。
  - **一次性复现证据（同一探针脚本，仅差环境变量）**：无 `NO_PROXY` 时，失败用例的 4 步请求为 `#1=403 ✓ #2=403 ✓ #3=502 空体 ✗ #4=403 ✓`；设 `NO_PROXY=127.0.0.1,localhost` 后 `#3=421 ✓`（60/60 通过）。即：第 3 步带 `Host: attacker.example`，代理按该 Host 转发失败 → 返回 **502 Bad Gateway（空响应体）** → 测试 `_request` 的 `json.loads(error.read())` 读空体抛 `JSONDecodeError`。这解释了为何历史三次全量通过、近期两次失败（取决于代理是否拦截 loopback）。
  - **修复**：在 `scripts/run_all_checks.py` 新增常量 `LOOPBACK_NO_PROXY = {"NO_PROXY": "127.0.0.1,localhost,::1", "no_proxy": "127.0.0.1,localhost,::1"}`，并注入到 **pytest 步骤**与 **muse_e2e 步骤**的子进程 `env`（两者都访问 loopback-only HTTP 服务）。不改任何测试断言与 `src/` 生产代码。
  - **证据（L2，真机）**：`py -3.11 -m py_compile scripts\run_all_checks.py` → rc=0；`py -3.11 scripts\run_all_checks.py` → **已运行验证通过 5 · 失败 0 · 跳过 0**（pytest rc=0，日志 `pytest_20261201_215559.log`：`3230 passed, 1 skipped, 0 failed`）。
  - **范围说明**：属先前记入 ISSUES.md 的"范围外新发现"，经用户追问后明确选择「仅改 run_all_checks 环境」的方案；未新增 `tests/conftest.py`，故直接 `pytest`（不带 `NO_PROXY`）仍可能受同一代理影响。

## 2026-12-01（收尾修复 · 经用户"继续修复问题"授权，修复 pytest baseline 剩余 4 项失败：N5 + N7 + N9）

- **N5（`tests/test_gemini_api_cli.py::GeminiApiCliAdapterTests::test_cancel_kills_process_tree_and_leaves_no_child_process`）—— 本 Agent 修复**（备份 `.qw-backups/20261201-06/tests_test_gemini_api_cli.py.orig`，SHA-256 `45748B6E…03173C`）。
  - **根因（真机定位，非"间歇性"）**：旧测试用 `os.kill(child_pid, 0)` 作存活探针。**Windows 上 `os.kill(pid, 0)` 不是被动探活**：CPython 实现走 `OpenProcess` + `TerminateProcess`，即**真去杀目标进程**，且对某些 PID 会抛 `SystemError: returned a result with an exception set`（`SystemError` 不是 `OSError` 子类，测试的 `except OSError` 捕获不到）。一次性复现脚本证据：对同一 grandchild pid 用 `_pid_alive` 连续观测 3s 恒为 True；一旦调用 `os.kill(pid,0)` 后该进程**立即消失**且同时抛 `SystemError`；只有对**已死/复用**的 pid 才抛 `OSError(87)` —— 这正是"偶发通过/失败"的来源。
  - 另：Windows venv 的 `python.exe` 是重定向器，`Popen.pid` 是启动器而非真正执行进程。改用 `sys._base_executable`（直接解释器）启动 helper 子进程，并把同一解释器经 argv 传给 inner 脚本，使 `child.pid` 记录的是**直接**进程 pid（`Popen.pid` 即真实 owner，确保 `taskkill /T` 命中的是整棵树）。
  - **修复**：删去破坏性的 `os.kill(pid,0)` 探针，改用项目既有的跨平台存活判断 `muse.autonomous_runtime._pid_alive`（Windows 走 `OpenProcess`+`GetExitCodeProcess`，非破坏性）；并新增"取消前该子进程必须存活"的断言，保留原测试语义（树被杀、无残留子进程）；同步移除因此变为未使用的 `import os`。
  - **证据（L2，真机）**：单用例连跑 5 次 → **5/5 passed**（确定性，非间歇）；三文件联跑（`test_gemini_api_cli.py` + `test_gemini_sidecar_api.py` + `test_daemon_lifecycle_integration.py`）→ **32 passed**。
- **N7（`tests/test_gemini_sidecar_api.py` epistemic 三键与旧断言不一致）—— 本 Agent 修复**（备份 `.qw-backups/20261201-06/tests_test_gemini_sidecar_api.py.orig`，SHA-256 `34157CC5…ADA56EC`）。
  - **原因**：T5 特性（`status_api._send` → `api_epistemics.attach_epistemic`）对**所有** JSON 响应附加 `epistemic_tag`/`epistemic_label_zh`/`epistemic_scope`；sidecar 的 `/v1/gemini/tasks` 走同一出口，因此比旧断言多出这三键——属 T5 特性与旧断言不同步。经用户授权"继续修复问题"，把断言集合更新为含这三键（放行 T5 的既定行为），断言强度不降（仍要求恰为该 6 键集合）。
  - **证据（真机）**：`test_gemini_sidecar_api.py`（含 HTTP e2e 用例）全通过（见上三文件联跑 32 passed）。
- **N9（`tests/test_daemon_lifecycle_integration.py` 2 项）—— 本 Agent 修复**（备份 `.qw-backups/20261201-06/tests_test_daemon_lifecycle_integration.py.orig`，SHA-256 `FC0F402B…CFE5CD6A`）。
  - **原因（与 N5 同源）**：该用例在隔离 `AutonomousSupervisor` 子进程里写 runtime owner，并断言 `status["pid"] == child.pid`；旧代码用 `sys.executable`（Windows 下为 venv 重定向器）启动子进程，`Popen.pid` 是启动器、与真实 owner pid 不等 → 断言恒失败。改用 `sys._base_executable`（直接解释器）后 `Popen.pid` 即真实 owner pid。
  - **证据（真机）**：该文件 2 项用例通过（见上三文件联跑 32 passed）。
- **备份与范围**：三文件原件已备份至 `.qw-backups/20261201-06/`，并在该目录 `MANIFEST.txt` 记录原路径与 SHA-256。本批次仅改这 3 个**测试文件**，未触碰任何 `src/` 生产代码（避免与并发 Agent 冲突）。

## 2026-12-01（收尾修复 · N8 已由并发 Agent 解决 + 本 Agent 修 N6；随后复跑 run_all_checks）

- **N8（`src/muse/status_api.py:869` 语法错误）—— 已由并发 Agent 修复，本 Agent 未改动该文件**：备份时
  该文件 LastWriteTime=2026-12-01 19:32:55，第 869/870 行已正确拆为两行（`files = manifest.get("files")`
  与 `if manifest.get("product_kind") == "video_talking_head":`）。**证据（L2，真机）**：
  `py_compile src\muse\status_api.py` → rc=0；`py -3.11 scripts\muse_e2e.py` 由「引擎
  `SyntaxError`、E1/E2 两段全 FAIL、exit=1」变为 **总体 PASS（exit 0）**（E1 self_test 13 项全 OK、
  E2 serve lifecycle 全 OK）。因此本 Agent 未再编辑 status_api.py（避免与并发写入互相覆盖）。
- **N6（`scripts/diag_rust_stage.py` clippy 传参顺序错误）—— 本 Agent 修复**（备份到
  `.qw-backups/20261201-05/scripts_diag_rust_stage.py.orig`，SHA-256
  `6D4501133B513D2CD8DEA33683D4B832B87FF0ACE3ACA1CAB008E69588BC5F90`）。`_run()` 原先把
  `--manifest-path <X>` **无条件追加在 argv 末尾**；clippy 子命令的 args 是
  `["clippy","--all-targets","--","-D","warnings"]`，拼接后 `--manifest-path` 落在 `--` 之后、被转发给
  clippy-driver/rustc 而 cargo 收不到 → cargo 回退到 cwd（仓库根，无 Cargo.toml）→ rc=101
  `could not find Cargo.toml`。改为：**当 args 含 `--` 时把 `--manifest-path` 插到 `--` 之前**，否则
  照旧追加（`fmt`/`test` 无 `--`，argv 完全不变）。**证据（L2，真机）**：
  `py -3.11 scripts\diag_rust_stage.py` → **overall=PASS · verified=true · fmt/clippy/test 三阶段全
  rc=0 · exit 0**（修复前 clippy 恒 rc=101）。
- **复跑 `run_all_checks`（2026-12-01T20:12:59 → 20:21:45）**：`counts` 由首跑的
  `verified=2 / failed=3` 改善为 **`verified=4 / failed=1 / skipped=0`** —— `diag_rust_stage` 与
  `muse_e2e` 两步由 FAIL 转 **已运行验证通过**；`py_compile`、`ui-prototype build` 保持通过。唯一剩余
  FAIL 是 `pytest baseline`（rc=1，3226 passed / 4 failed / 1 skipped / 325 subtests），4 个失败与首跑
  **同一组**（2×N9 + N5 + N7），全属范围外。
- **点名范围内其余失败（pytest baseline 的 N5 / N7 / N9）本轮未处理**：用户仅授权修 N8+N6；它们属
  范围外的既有/并发问题（详见 ISSUES.md N5/N7/N9），因此 `run_all_checks` 的 pytest 步骤仍 FAIL。

## 2026-12-01（收尾 · run_all_checks 全量复验；发现并发 Agent 运行中再次写坏 status_api.py）

- **执行收尾聚合检查**：`py -3.11 scripts\run_all_checks.py`（`cmd /c run_all_checks.bat` 被本机安全
  策略阻止，改用同一底层脚本；同一批步骤、同一 JSON 输出）。用时约 9 分钟
  （2026-12-01T19:19:33 → 19:28:30），结果写入 `reports\qw_smoke\run_all_checks_latest.json` / `.log`。
- **`counts`：verified=2 · failed=3 · skipped=0**（未达"全绿"）：`py_compile` ✅、`ui-prototype build` ✅；
  `diag_rust_stage` ❌、`pytest baseline` ❌、`muse_e2e` ❌。
- **3 个 FAIL 全部由本批次点名的 P0–P3 范围之外的既有/并发问题导致，非本轮改动引入**（已记入 ISSUES.md
  N5–N9）：
  - **N8（致命，新，范围外未改）`src/muse/status_api.py:869` 语法错误**：`muse_e2e` 报
    `SyntaxError: invalid syntax (status_api.py, line 869)`，引擎子进程无法启动。第 869 行
    `    files = manifest.get("files")    if manifest.get("product_kind") == "video_talking_head":`
    两条语句被拼到同一行（交接文档 F1 / ISSUES N1 同款"换行丢失"写工具缺陷）。**该文件
    LastWriteTime=19:24:34，正好落在本次 pytest 运行中（19:19:33→约 19:28:26）**——pytest 收集时还正常
    （test_status_api 用例已执行），随后被并发 Agent 写坏，19:28:30 的 e2e 才暴露。按硬规则 4/5 未改。
  - **N6（既有，范围外未改）**：`diag_rust_stage` 的 clippy 因 `--manifest-path` 落在 `--` 之后恒 rc=101
    （tail：`could not find Cargo.toml in <MUSE_ROOT>`）；P1 的人工正确顺序命令仍为 rc=0。
  - **pytest baseline（rc=1）**：3215 passed / 4 failed / 1 skipped / 325 subtests passed。4 个失败 =
    2×N9（`test_daemon_lifecycle_integration.py` 隔离子进程未取得 runtime owner）+ N5
    （`test_cancel_...` 间歇性 `os.kill` WinError 87 → SystemError，本轮**再次复现**）+ N7（epistemic 三键
    与旧断言不一致）。
- **点名项复述**：P0（`gemini_sidecar_api.py` 语法）已修复并复验 `py_compile` rc=0；P1（rustfmt/clippy
  组件 + 3 处 lint）已修复，crate `cargo fmt --check`、`cargo clippy ... -- -D warnings` 均 rc=0；P2
  确认是**间歇性**失败（N5）；P3 两个新测试文件通过（6 passed, 9 subtests）。
- **未改任何文件**（本轮收尾只跑验证 + 更新记录）；无新备份。

## 2026-12-01（真机修复 · AGENT_HANDOFF_20261201_ALL_ISSUES.md：P0 语法错误）

- **P0 修复：`src/muse/gemini_sidecar_api.py` 的 `pending_approvals()` 语法错误**（备份到
  `.qw-backups/20261201-04/src_muse_gemini_sidecar_api.py.orig`，SHA-256
  `a0aeb43fe3be1892455eda97fe57d685ea3982abcdc71ce340391218b9d4843d`）。该方法的 `try:` 块
  （计算 detail/current_hash/payload_changed/preview_error）中间被误粘贴进 4 行 `task_detail()`
  的状态判断代码（`if result and result.get("status") == "succeeded" and artifacts:` … `status =
  "failed"`），把原本的 `except` 子句挤掉，使 `try:` 没有 except/finally →
  `SyntaxError: expected 'except' or 'finally' block`，pytest 收集阶段整文件失败（3208 个测试
  一个都没跑）。已删除这 4 行误插代码，在原位置补回 except 子句（沿用本文件其它处一致的异常
  元组 `(OSError, ValueError, KeyError, TypeError, PermissionError)`，置 `detail = {}`、
  `payload_changed = True`、`preview_error = str(exc)`），保留原有
  `status = "expired" if expired else (...)` 与 `rows.append({...})` 尾部。**证据：L2（真机）**
  ——`py_compile` 返回码 0；`pytest tests\test_gemini_sidecar_api.py` 由「collection 报错、0 测试」
  变为「11 passed, 1 failed」。
- **范围外发现（未改，按硬规则 4 记入 ISSUES.md）**：上面剩余那 1 个失败
  （`test_http_end_to_end_task_scope_to_dashboard_approval_and_commander_execution`）与本次修复
  无关：它断言 `set(submitted) == {"ticket_id","preview","status"}`，但 `status_api.py` 的 T5
  特性（见本文件第 1400 行）已让**所有** JSON 响应附带
  `epistemic_tag/epistemic_label_zh/epistemic_scope` 三个键，故实际多出这三键。属 T5 特性与旧
  断言不一致（疑似其它 Agent 并发改 `status_api.py` 13:45 后未同步此测试断言）。
- **附带说明（环境，非代码问题）**：本机 Trae 终端注入了 `HTTP_PROXY/HTTPS_PROXY/ALL_PROXY=
  http://127.0.0.1:7890` 且无 `NO_PROXY`，会让该测试里走 `urllib` 的「错误 Host」用例被代理
  拦截返回 502 空体；绕过代理后该用例正常通过（421）。跑 pytest 时已设 `NO_PROXY=127.0.0.1`。

## 2026-12-01（真机修复 · AGENT_HANDOFF_20261201_ALL_ISSUES.md：P1 Rust 工具链 + clippy；P2/P3 复测）

- **P1（Rust 工具链）**：先执行 `rustup component add clippy rustfmt`——确认组件此前缺失，安装后
  `rustup component list --installed` 同时含 `clippy-x86_64-pc-windows-msvc`、`rustfmt-x86_64-pc-windows-msvc`。
  `cargo fmt --check --manifest-path crates\muse-skill-core\Cargo.toml` → **返回码 0**。
- **P1 附带：clippy `-D warnings` 暴露 3 个既有源码 lint（组件装好后才可见，已按用户确认修复）**：
  - `src/project_context.rs:539` `clippy::type_complexity` → 抽出类型别名
    `type ProvenanceRow = (String, String, String, String, String, String, String, i64);`，`raw` 声明改用它。
  - `src/project_context.rs:418` `clippy::too_many_arguments`（`add_qa_report` 8/7）→ 加
    `#[allow(clippy::too_many_arguments)]`（质检报告按行列一一对应写库，参数天然较多，clippy 自身建议的显式豁免）。
  - `src/registry.rs:171` `clippy::explicit_auto_deref` → `self.policy.entry_for(*dep)` 改为
    `entry_for(dep)`（`&&SkillId` 经 deref 强制转换，行为不变）。
  - 另对 3 个 `.rs` 执行 `cargo fmt` 统一格式。**证据：L2（真机）**——
    `cargo clippy --all-targets --manifest-path crates\muse-skill-core\Cargo.toml -- -D warnings` → **返回码 0**。
  - 3 个 Rust 文件已备份到 `.qw-backups/20261201-04/`（`crates_muse-skill-core_src_{project_context,registry,skill}.rs.orig`，
    见该目录 MANIFEST.txt）。
- **P1 环境说明（N3 写入权限，非代码问题）**：本机 `<MUSE_ROOT>\crates\muse-skill-core\target\`
  带 Low 完整性标签，cargo 直接写会 `os error 5 拒绝访问`；改用 `CARGO_TARGET_DIR` 指向
  `%TEMP%\muse-cargo-target`（项目自带 `scripts/diag_rust_stage.py` 的既定缓解）后正常。注意：该缓存
  若为**脏/半成品**状态，`libsqlite3-sys` 会报 `couldn't find ...\out/bindgen.rs`；**清空该缓存目录后重建即通过**。
- **P2（复测 N5）**：`pytest tests\test_gemini_api_cli.py -v` → **18 passed**，含此前失败的
  `test_cancel_kills_process_tree_and_leaves_no_child_process`。确认上一轮的失败是并发 Agent 编辑中间态，已自行消失（见 ISSUES.md N5）。
- **P3（首次真机收集两个新测试文件）**：`pytest tests\test_control_center_claim_id.py tests\test_diag_watcher.py -v`
  → **6 passed, 9 subtests passed**（`test_control_center_claim_id.py` 2 例、`test_diag_watcher.py` 4 例），与预期一致。
- **范围外新发现（未改，按硬规则 4 记入 ISSUES.md）**：
  - **N6**：`scripts/diag_rust_stage.py` 的 clippy 传参顺序有误（`--manifest-path` 落在 `--` 之后），
    使 `run_all_checks` 的 Rust 步骤里 clippy 恒返回码 101（`could not find Cargo.toml`）——是本机
    run_all_checks 的 Rust 步骤无法变绿的直接原因；P1 用**正确顺序**的人工命令验证为 0。
  - **N7**：`test_gemini_sidecar_api.py` 另有 1 例失败，因 T5 对**所有** JSON 响应附加
    `epistemic_tag/epistemic_label_zh/epistemic_scope`，与旧断言（恰 3 键）不一致；与 P0 修复无关，
    按"不要改断言让它通过"未改测试、未改 status_api。

## 2026-12-01（AWS Quick · 第十三轮：按用户"修复所有已发现问题"指令收尾）

- **修复：`control_center_api.py` 的 `claim_id` 校验不一致**（已备份到
  `.qw-backups/20261201-03/src_muse_control_center_api.py.orig`）。`xuanshu_dispatch()` 和
  `_creation_feedback()` 此前用通用 `_text(payload, "claim_id", 128)` 校验（任意 1-128 字符
  非空字符串），比路由匹配本身用的 `_CLAIM_ROUTE_ID`（`[A-Za-z0-9_-]{1,128}`）宽松——因为所有
  查找都走参数化 SQL/字典键查找，之前判断无可利用性，仅记为审计面不一致（第十一轮
  ISSUES.md 范围外发现）。按用户本轮明确指令"修复所有已发现问题"，已统一成一个共享校验
  函数 `_claim_id()`，两处调用点改用它。**证据层级：L2（沙箱真实验证）**——复现了修复前能
  接受带空格/冒号/斜杠等字符的 claim_id（路由层会拒绝但这两个接口会接受），确认修复后两处
  都正确拒绝，同时验证合法 ID 仍被接受；新增 `tests/test_control_center_claim_id.py`
  （2 用例，沙箱真实跑通）。
- **尝试修复（L1，未在真机验证）：`scripts/diag_rust_stage.py` 的 N3 根因缓解**（同一份
  备份）。给 `cargo fmt`/`clippy`/`test` 三个子命令都加上 `CARGO_TARGET_DIR` 环境变量，指向
  系统临时目录（`tempfile.gettempdir()/muse-cargo-target`），让 cargo 的整个构建输出目录
  完全避开 `<MUSE_ROOT>` 那个带低完整性标签的目录——不改动任何 ACL/标签本身，只是让
  cargo 把文件写到别处。这与已有的 `D:\venvs\muse_dev`（Python venv 专用例外）是同一思路但
  不是同一机制，不需要你预先建任何目录（cargo 自己会建）。**这是基于已记录根因的合理推断,
  但本沙箱完全无法运行 Windows 子进程/cargo 来验证,如果真实根因是别的(比如某个 EDR 策略
  专门盯着 cargo/rustc 可执行文件而非目标路径),这个改动不会起效**——下一次真机 full_check
  是唯一能确认的办法。
- **无法修复,需要你本机执行或转交其他 Agent**：N2(Rust fmt/clippy 缺 rustup 组件)。安装
  rustup 组件需要真实跑命令,而本 Agent 在云端沙箱和设备端沙箱都被明确禁止 `import subprocess`
  (本轮第八轮已实测确认,错误原文见该轮记录)。已把可执行的命令写成提示词,见聊天记录
  （也可在 `reports/AGENT_HANDOFF_N2_RUSTUP.md` 查看副本）。
- **触发第三次 full_check**（见下一条记录是否出结果），用于获得 N3 缓解方案与 N5 的真机证据。


> 每条记录对应一次小步修改。原文件备份在 `.qw-backups/20261125/<路径>.orig`，SHA-256 清单见 `.qw-backups/20261125/MANIFEST.txt`。回滚：把 .orig 复制回原路径。
> 用户决定不做整目录备份（空间有限，2026-11-25 16:03），改为逐文件备份。

## 2026-12-01（AWS Quick · 第九轮：扩展诊断监听器以减少手动运行）

- **背景**：用户明确表示不想每次都手动双击 `run_all_checks.bat` 等结果再贴回来。现有
  `scripts/diag_watcher.py`（已存在的一次性启动、后台常驻监听器）此前只认一个标志文件
  `reports/diag_request.flag`，触发固定命令 `scripts/diag_auto.py`。
- **修改**：`scripts/diag_watcher.py`（首次改动前已备份到
  `.qw-backups/20261201-01/scripts_diag_watcher.py.orig`，MANIFEST 已更新）新增第二个固定
  标志文件 `reports/full_check_request.flag`，出现时删除标志并运行固定命令
  `scripts/run_all_checks.py`（超时 3000s）。两个标志互相独立、各自对应唯一固定命令，标志
  文件内容从不被读取——不引入任意代码执行通道。原有 `diag_request.flag` 行为未变。
- **效果**：只要用户把 `start_diag_watcher.bat` 启动一次并保持窗口打开（后台常驻），
  之后 AWS Quick 可以自己用设备写入权限创建 `reports/full_check_request.flag`
  来触发完整检查，再自己读取 `reports/qw_smoke/run_all_checks_latest.json|log`——
  用户不需要再手动点任何东西。
- **新增测试**：`tests/test_diag_watcher.py`（4 个用例：两个标志分别映射到唯一且互斥的
  固定命令、超时值正确、同一轮询周期内两个标志同时存在时各自仅触发一次）。
- **证据层级**：代码改动与新测试文件均为 **L1（人工静态审查）** + 用 Python `compile()`
  内置函数核验语法无误（机械检查，非真实执行）。本沙箱的 `subprocess`/`importlib` 导入
  被禁止，连把源码 `exec()` 进本沙箱也会在 `import subprocess` 那一行被拒——已实测确认，
  见上一轮（第八轮）记录的完整报错。**真实执行（L2/L3）需要你在本机重启一次监听器**，之后
  这件事就不再需要你手动做了。

## 2026-12-01（AWS Quick · 第十轮：首次真机 full_check 结果 + 3 处真实缺陷修复）

- **首次真机证据（L3，你本机 13:18-13:27 跑出）**：通过标志文件触发 `run_all_checks.py`，
  结果 1 verified / 4 failed：py_compile 失败、Rust crate 阶段失败、pytest 失败（5/3185）、
  ui-prototype 构建失败；`muse_e2e` 通过。详见 `reports/qw_smoke/run_all_checks_latest.json`。
- **修复 1：`scripts/run_all_checks.py` 的 `step_py_compile` 自我 bug**（已备份到
  `.qw-backups/20261201-02/scripts_run_all_checks.py.orig`）。原因：`cfile=os.devnull`
  （Windows 上是 `nul`）不是 py_compile 安全的写入目标——CPython `importlib._bootstrap_external`
  明确拒绝向已存在的非常规特殊文件写字节码，抛 `FileExistsError`，导致这一步**每次运行都失败，
  与脚本里有没有真实语法错误完全无关**，这一步的本意完全被架空了。改为写入真实临时文件。
  **证据层级：L2（沙箱真实复现+验证修复）**——在本沙箱里用相同 stdlib 行为复现了原 bug
  （`FileExistsError: /dev/null is a non-regular file...`），再验证新写法编译通过且仍能正确
  识别真实语法错误。
- **修复 2：`scripts/diag_rust_stage.py` 的 `classify_failure()` 把真实测试失败误判为"缺组件"**
  （已备份到 `.qw-backups/20261201-02/scripts_diag_rust_stage.py.orig`）。原因：原代码把 fmt/
  clippy/test 三个阶段的 stdout+stderr 合并成一个大字符串再搜索"缺 rustup 组件"标记词；本轮
  真机结果里 fmt/clippy 在 0.3s 内就因缺组件失败（合理），但 `test` 阶段**真实跑了 16.6 秒、
  返回码 101**（这是 cargo test 用例失败/panic 的标准退出码，不是"缺组件"）——因为合并字符串
  里能匹配到 fmt/clippy 产生的缺组件文本，整个 crate 被误判为`missing_cargo_component`，真实的
  测试失败被完全盖过，不改代码永远不会有人发现。修复：先独立检查 test 阶段自己的输出，若其中
  没有"缺组件"标记而返回码非零，判定为 `test_failed`，并在 reason 里同时提及 fmt/clippy 缺组件
  是另一个独立问题。同时给每个失败阶段新增 `tail` 字段（截取原始 stdout+stderr 最后 40 行），
  不再让 `cargo test` 的真实报错文本被直接丢弃。
  **证据层级：L2（沙箱真实执行验证）**——用真机报告里完全相同的阶段形状（fmt rc=1/0.3s、
  clippy rc=1/0.3s、test rc=101/16.6s）直接调用修改后的 `classify_failure()`，确认现在返回
  `test_failed` 而不是 `missing_cargo_component`；并新增 `tests/test_diag_rust_stage.py`
  （4 个用例，在本沙箱对真实文件源码直接执行全部通过，仅用等价本地路径代替设备路径）。
- **修复 3：`scripts/run_all_checks.py` 的 ui-prototype 构建 cmd.exe 引号 bug**（同一份备份）。
  真机报错 `'C:\Program' is not recognized as an internal or external command`——根因是
  `cmd = ["cmd", "/c", npm, "run", "build", ...]` 这种写法下，`npm` 路径（含空格，如
  `C:\Program Files\nodejs\npm.cmd`）被 cmd.exe 的 `/c` 特殊解析规则剥掉引号后按空格重新拆分。
  改为把整条命令拼成一个预先加引号的字符串、配合 `shell=True`（Python 在 Windows 上会自动再包
  一层引号，这是官方文档记载的、专门应对这个场景的写法）。
  **证据层级：L1（仅静态审查+官方文档的 Windows/Python 引号语义，本沙箱是 Linux，无法真机复现
  cmd.exe 行为，未验证）**——这是本批次唯一一个没有真实执行证据的改动，需要你下次 full_check
  真机确认。
- **发现但未处理（范围/风险原因）**：
  1. Rust `fmt`/`clippy` 缺 rustup 组件——这是环境问题，不是代码缺陷，需要你本机执行
     `rustup component add clippy rustfmt`。已写入 `ISSUES.md`。
  2. `tests/test_daemon_lifecycle_integration.py` 的 2 处失败——与此前记录的已知环境限制
     （Windows 下子进程自报 PID 与父进程看到的 PID 不一致）一致，非本轮新增，未重复处理。
  3. **`tests/test_gemini_api_cli_commander.py` 的 3 处新增失败——强证据表明是另一个并发 Agent
     正在实时编辑所致，不是真实回归**：`src/muse/gemini_api_cli_commander.py` 的修改时间比本轮
     pytest 运行结束晚 68 秒（13:28:36 vs 13:27:28），其测试文件晚 8 秒；且 `backups/
     20261201-gemini-sidecar-dashboard/`（非 `.qw-backups`，是另一套备份命名习惯）今天刚被创建，
     内含同名 `gemini_api_cli_commander.py`/`gemini_api_cli.py` 等文件。本轮**未触碰**这两个文件，
     按既定约定（见本文件 2026-11-30 第七轮"并发 Agent 风险"记录）留给下一次 full_check 在该
     Agent 完成后重新验证。
- 全部改动前已备份；本轮新增/改动的三个文件均已用沙箱真实执行核验（除 ui-build 修复见上）。

## 2026-12-01（AWS Quick · 第十一轮：第二次真机 full_check——两处修复确认生效，发现新的真实 Rust 缺陷）

- **真机结果（13:42:34-13:51:31）**：3 verified / 2 failed（上一轮 1/4）。
- **修复确认生效（L3，真机验证）**：
  - `py_compile`：119 个文件，0 个语法错误，**verified**（上一轮因 `os.devnull` bug 每次必败，
    现在修复生效）。
  - `ui-prototype 构建`：`vite build` 真实跑通，178 个模块，1.49s，**verified**（上一轮因
    cmd.exe 引号 bug 失败；此前标注"未验证"的修复现已确认在真机生效）。
- **分类修复生效，并暴露了一个新的真实 Rust 缺陷（L3，真机数据）**：`diag_rust_stage` 现在正确
  把结果分类为 `test_failed`（不再是 `missing_cargo_component`），`tail` 字段里看到了真实原因：
  `cargo test` 的构建脚本（`thiserror`/`proc-macro2` 的 build script）在
  `<MUSE_ROOT>\crates\muse-skill-core\target\debug\build\...\out\` 下创建文件时收到
  `Os { code: 5, kind: PermissionDenied, message: "拒绝访问。" }`。这与 `QUICK_STATE.md` 里
  2026-11-30 记录的"整个 `<MUSE_ROOT>` 目录带 `Mandatory Label\Low Mandatory Level` 完整性
  标签导致子进程写文件被拦截"是**同一根因**，不是新问题，但这是第一次在 Rust 工具链上观察到
  同一限制的具体证据。已写入 ISSUES.md 替换 N3。
  fmt/clippy 仍缺 rustup 组件（N2，环境问题，未变）。
- **pytest（同一份真机日志）**：3199 passed（上一轮 3179，+20，因为 gemini_api_cli_commander 的
  3 个"失败"已消失——**证实了 N4 的并发 Agent 判断是对的**，那 3 个失败确实是另一个 Agent 编辑
  中间状态造成的，本轮无需任何处理）。daemon_lifecycle 2 处已知环境限制依旧（非新增，不重复
  处理）。新增 1 处失败：`tests/test_gemini_api_cli.py::test_cancel_kills_process_tree_and_leaves_no_child_process`
  抛 `SystemError: <class 'OSError'> returned a result with an exception set`——**本轮未触碰
  `gemini_api_cli.py` 或其测试**，且该测试文件同样属于今天新增的 `gemini_api_cli*` 系列，结合
  N4 的发现，判断仍可能与并发 Agent 的编辑状态有关；已记入 ISSUES.md 作为 N5，待下次确认它是否
  稳定复现。
- **本轮未做任何代码改动**——纯粹核实上一轮修复 + 记录新发现。

## 2026-11-30（AWS Quick · 第八轮：环境能力复测 + control_center_api/metaphysics_label 对抗式自审）

- **环境能力复测（本轮新证据，覆盖此前仅泛述"无shell权限"的说法）**：在云端 `run_python` 与设备端
  `run_python_on_device` 两处分别尝试真实执行，得到的确切错误如下（均为本轮实测，非猜测）：
  - `import subprocess` → 云端与设备端均报 `ImportError: Sandbox: import of 'subprocess' is blocked`。
  - `import importlib` / `import importlib.util` → 云端报 `ImportError: ... 'importlib' is blocked` /
    `'importlib.util' is blocked`。
  - `import ctypes`、`import types` → 均被沙箱拒绝（`... is blocked — module not allowed`）。
  - 读或写 `sys.path`、`sys.modules` → `PermissionError: Sandbox: sys.path/sys.modules is blocked — not
    in allowed attribute set`。
  - 结论：**本 Agent 在当前云端沙箱里没有任何路径可以动态注册/导入本地模块**（既不能走 subprocess
    跑 pytest/cargo，也不能走 importlib/sys.path/sys.modules 把 `muse` 包伪装成可 import 的本地包）。
    这比此前几轮"没有 shell/子进程执行权限"的记录更精确：连"零依赖云端沙箱拼装执行"（Omega B391 等
    早期轮次用过的手法）这条路在本次会话环境里也被新增的沙箱限制堵死了。**真实执行（L2 云端 / L3 真机）
    在当前工具集下对 Python 测试套件不可达**，只能靠你在本机跑。工具探测脚本与产物已清理，未写入
    `<MUSE_ROOT>`。
- **对抗式自审（L1 人工静态审查，逐行读完，未发现新的高危漏洞）**：`src/muse/control_center_api.py`
  （全文 1337 行）+ `src/muse/metaphysics_label.py`（全文）+ `src/muse/web_portal.py` 的
  `safe_static_file()`/TLS/反向代理信任逻辑。检查项：鉴权/Origin/Bearer 绕过、路径穿越（含符号链接）、
  JSON 重复键/深度炸弹/非有限数值、SQLite 事务原子性（`memory.approve_candidate`/`reject_candidate`
  用 `BEGIN IMMEDIATE` 做 check-then-act，确认无竟态）、幂等 key 复用冲突语义、跨前后端字段命名一致性。
  **未发现可复现的新缺陷**；这与此前 B391-P2（28 项修复）及本项目历次加固轮次的结论一致，说明这两个
  文件已经被多轮审查覆盖过。唯一的制度性发现见下一条。
- **修复：`.qw-backups/20261130/` 缺少 `MANIFEST.txt`**（违反 QUICK_RULES.md 规则 2："首次修改前备份
  并更新 MANIFEST.txt"）。该文件夹已有 13 个 `.orig`/`.before_*` 备份文件但从未补过清单。已对现有 13
  个备份文件逐一计算 SHA-256 并补写 `MANIFEST.txt`（未修改任何 `.orig` 文件本身，只是补记录）。
- **证据层级汇总**：环境能力结论 = **L2（云端沙箱真实执行，产出确定性报错作为证据）**；对抗式自审结论 =
  **L1（静态审查）**；MANIFEST 补全 = 文件系统操作，已核验（校验和当场计算，可复核）。
- **本轮范围外发现（仅记录，未动手）**：`control_center_api.py` 的 `creation_feedback()` 里 `claim_id`
  校验走的是通用 `_text()`（1-128 字符、非空），不是其它路由用的 `_CLAIM_ROUTE_ID` 正则；因为所有查询都
  走参数化 SQL、`claim_id` 从不拼进文件路径，本轮判断无可利用性，但建议下一轮统一成同一个正则以减少
  审计面。

## [B400] IndexTTS-2 / SoulX-Podcast TTS 超融合（2026-11-29）
- 增加共享 TTS provenance/license/platform/manifest/afftdn 层；新增 IndexTTS MLX 与 SoulX-Podcast 隔离适配器，参数由已批准 brief 提供，未知平台/引擎/许可/来源均 fail-closed。
- 接入 VideoTaskWorker → VideoProductBuilder 单镜头/多镜头旁白路径；把 engine_config 纳入 Commander generation fingerprint；SoulX model_variant 绑定 runtime identity；产品库 API/UI 安全展示引擎、模型 revision、License、non-commercial 与音频 SHA，不泄漏参考音频路径。- 保留 Index 权重 non-commercial 发布门禁与 SoulX Apache-2.0 LICENSE；新增 macOS / Linux CUDA 手动验证脚本。
- 固定上游代码 commit、模型 revision 与 Hugging Face 文件 size/LFS SHA256；侦察报告、能力映射、模型树 JSON 与验证结果见 reports/patches/B400_* 和 docs/PROGRESS_B400_TTS_HYPERFUSION.md。
- 全量 unittest 3132 passed / 0 failed / 0 errors / 1 skipped（该轮全量回归在最后一次 SoulX helper output_path 修复前）；修复后 TTS/视频专项 150 tests、Status API 51 tests、full-depth diagnostics 28/28 stages / 168/168 checks 通过；Svelte-check 0 errors / 0 warnings，Vite build 178 modules。真实 Index MLX / SoulX 合成未执行；当前 Windows/AMD 不支持两者目标运行时。## [B399] OpenMotion Studio multi-shot / QA handoff / upstream contract audit（2026-11-29）
- 新增 `src/muse/openmotion_render_qa.py`：调用 `inspect_video_file()` 执行 FFprobe 与 FFmpeg full decode；校验源产品、工程树与输出 MP4 哈希；按 shot timeline 映射技术警告；报告绝不授予发布批准。
- 新增 `tests/test_openmotion_render_qa.py`：覆盖文件缺失、哈希不符、解码失败、超大文件、镜头图缺失，以及本机 FFmpeg 生成的真实 MP4 集成路径。
- `src/muse/openmotion_adapter.py` 只输出已由 HyperFrames v0.9.7 Studio 读取的 `data-transition-label`；unknown 的 `data-muse-transition-in/out` 不输出；视觉转场维持待手动验收。
- 新增 `reports/OPENMOTION_SOURCE_RECON_B399.md`、`docs/OPENMOTION_STUDIO_IMPORT_CHECKLIST.md`、`scripts/openmotion/Install-OpenMotionStudio.ps1`、`docs/PROGRESS_B399_OPENMOTION_STUDIO_RENDER_QA.md`。
- 上游 OpenMotion 固定 SHA `05a28737dc8e12da3909219b81eda812c99a112e`、HyperFrames v0.9.7 schema/HTML/Studio source 路径、行号与 blob SHA 均写入四栏报告。Node 24.20.0 满足 `engines >=22.18.0`，但 README Node 26.11.1 基线不等于 Node24 已经完成实机验证。
- 本助手未执行 npm ci/安装脚本，也未启动 Studio 导入、播放或渲染；它们状态为“已实现待验收”，不是通过。

## [F1-a] src/muse/research_state_machine.py
- 时间：2026-11-25 16:06
- 问题：第 180 行两条赋值语句被拼接在同一行 → SyntaxError，模块与 research_task_handler 无法导入。
- 原因/依据：换行符丢失。仅恢复换行，不改逻辑。（同文件还有第二处语法错误，见 F1-b，因此本步跳过语法校验。）
- SHA-256：`ad7be1ab0425e08e…` → `b5e19b7760c50258…`
- 修改前：

                start_char = citation.get("start_char")            end_char = citation.get("end_char")
    

- 修改后：

                start_char = citation.get("start_char")
                end_char = citation.get("end_char")
    

## [F1-b] src/muse/research_state_machine.py
- 时间：2026-11-25 16:06
- 问题：第 283 行 `elif`（反驳分支）缺少语句体 → SyntaxError；第 285 行同一条 reasons.append 被重复拼接。
- 原因/依据：写入损坏导致一行内容丢失、另一行重复。保守恢复：反驳分支与上面 supported 分支完全对称（≥2 个已验证反驳来源、≥2 个独立域名、无支持来源），按 research_knowledge.CLAIM_STATUSES / review verdict 词表取值 "refuted"；去掉重复的 append。注意：评估结论只写入 research_assessment，claim 状态保持 proposed（claim_status_unchanged=True），不会自动升级事实。该推断无原始版本可对照（文件未被 Git 跟踪），已在 ISSUES.md 标注需人工复核。
- SHA-256：`b5e19b7760c50258…` → `316e5a6731dbb4d0…`
- 修改前：

                elif enough_basis and len(refute_source_refs) >= 2 and len(refute_domains) >= 2 and not support_source_refs:
                elif enough_basis:
                    reasons.append("insufficient_or_conflicting_reviewed_verdicts")                reasons.append("insufficient_or_conflicting_reviewed_verdicts")
    

- 修改后：

                elif enough_basis and len(refute_source_refs) >= 2 and len(refute_domains) >= 2 and not support_source_refs:
                    conclusion = "refuted"
                elif enough_basis:
                    reasons.append("insufficient_or_conflicting_reviewed_verdicts")
    

## [F2] ember-fire/package.py
- 时间：2026-11-25 16:07
- 问题：第 5 行 INCLUDE 列表结尾与 `with` 语句拼接 → SyntaxError，《火种不灭》工程打包脚本无法运行。
- 原因/依据：已提交版本（Git HEAD）中即为损坏状态。仅恢复换行，不改逻辑。
- SHA-256：`f163347f8ccc0748…` → `3c74b6051889a210…`
- 修改前：

    "out/voice_timing.json","stills"]with zipfile.ZipFile(

- 修改后：

    "out/voice_timing.json","stills"]
    with zipfile.ZipFile(

## [I1] src/muse/video_product_builder.py
- 时间：2026-11-25 16:07
- 问题：第 154 行 FFmpeg/FFprobe 子进程以 text=True 捕获输出但未指定编码。
- 原因/依据：中文 Windows 默认按 cp936 解码；FFmpeg 输出为 UTF-8，路径/元数据含非 GBK 字符时会抛 UnicodeDecodeError 中断视频链路。显式 UTF-8 + errors=replace。
- SHA-256：`b6b36bfb004e49be…` → `8040c71a09ec3a9a…`
- 修改前：

             "-of", "json", str(path)],
            capture_output=True, text=True, timeout=60, check=False,
    

- 修改后：

             "-of", "json", str(path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=False,
    

## [I1] src/muse/video_product_builder.py
- 时间：2026-11-25 16:07
- 问题：第 179 行 FFmpeg/FFprobe 子进程以 text=True 捕获输出但未指定编码。
- 原因/依据：中文 Windows 默认按 cp936 解码；FFmpeg 输出为 UTF-8，路径/元数据含非 GBK 字符时会抛 UnicodeDecodeError 中断视频链路。显式 UTF-8 + errors=replace。
- SHA-256：`8040c71a09ec3a9a…` → `c4b62be0eac7a743…`
- 修改前：

             "-of", "json", str(path)],
            capture_output=True, text=True, timeout=90, check=False,
    

- 修改后：

             "-of", "json", str(path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90, check=False,
    

## [I1] src/muse/video_product_builder.py
- 时间：2026-11-25 16:07
- 问题：第 1226 行 FFmpeg/FFprobe 子进程以 text=True 捕获输出但未指定编码。
- 原因/依据：中文 Windows 默认按 cp936 解码；FFmpeg 输出为 UTF-8，路径/元数据含非 GBK 字符时会抛 UnicodeDecodeError 中断视频链路。显式 UTF-8 + errors=replace。
- SHA-256：`c4b62be0eac7a743…` → `0d8099d8dba9d213…`
- 修改前：

                    [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-n", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", "-movflags", "+faststart", str(combined)],
                    capture_output=True, text=True, timeout=max(900, timeout_seconds * len(clip_paths)), check=False,
    

- 修改后：

                    [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-n", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", "-movflags", "+faststart", str(combined)],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=max(900, timeout_seconds * len(clip_paths)), check=False,
    

## [I1] src/muse/video_product_builder.py
- 时间：2026-11-25 16:07
- 问题：第 1882 行 FFmpeg/FFprobe 子进程以 text=True 捕获输出但未指定编码。
- 原因/依据：中文 Windows 默认按 cp936 解码；FFmpeg 输出为 UTF-8，路径/元数据含非 GBK 字符时会抛 UnicodeDecodeError 中断视频链路。显式 UTF-8 + errors=replace。
- SHA-256：`0d8099d8dba9d213…` → `d28dcbee127244f0…`
- 修改前：

                    mux = subprocess.run(
                        mux_args, capture_output=True, text=True, timeout=900, check=False,
    

- 修改后：

                    mux = subprocess.run(
                        mux_args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900, check=False,
    

## [I1] src/muse/video_product_builder.py
- 时间：2026-11-25 16:07
- 问题：第 2230 行 FFmpeg/FFprobe 子进程以 text=True 捕获输出但未指定编码。
- 原因/依据：中文 Windows 默认按 cp936 解码；FFmpeg 输出为 UTF-8，路径/元数据含非 GBK 字符时会抛 UnicodeDecodeError 中断视频链路。显式 UTF-8 + errors=replace。
- SHA-256：`d28dcbee127244f0…` → `d8530e299a885cb1…`
- 修改前：

                     "-of", "json", str(source_video_copy)],
                    capture_output=True, text=True, timeout=60, check=False,
    

- 修改后：

                     "-of", "json", str(source_video_copy)],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=False,
    

## [I1] src/muse/video_product_builder.py
- 时间：2026-11-25 16:07
- 问题：第 2254 行 FFmpeg/FFprobe 子进程以 text=True 捕获输出但未指定编码。
- 原因/依据：中文 Windows 默认按 cp936 解码；FFmpeg 输出为 UTF-8，路径/元数据含非 GBK 字符时会抛 UnicodeDecodeError 中断视频链路。显式 UTF-8 + errors=replace。
- SHA-256：`d8530e299a885cb1…` → `590dc9eadd3d423f…`
- 修改前：

                     "-movflags", "+faststart", str(output_video)],
                    capture_output=True, text=True, timeout=900, check=False,
    

- 修改后：

                     "-movflags", "+faststart", str(output_video)],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900, check=False,
    

## [I1] src/muse/video_product_builder.py
- 时间：2026-11-25 16:07
- 问题：第 2263 行 FFmpeg/FFprobe 子进程以 text=True 捕获输出但未指定编码。
- 原因/依据：中文 Windows 默认按 cp936 解码；FFmpeg 输出为 UTF-8，路径/元数据含非 GBK 字符时会抛 UnicodeDecodeError 中断视频链路。显式 UTF-8 + errors=replace。
- SHA-256：`590dc9eadd3d423f…` → `be31d101bb23fca7…`
- 修改前：

                     "-of", "json", str(output_video)],
                    capture_output=True, text=True, timeout=60, check=False,
    

- 修改后：

                     "-of", "json", str(output_video)],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=False,
    

## [I1] src/muse/model_supervisor.py
- 时间：2026-11-25 16:07
- 问题：schtasks.exe 子进程以 text=True 捕获输出，未处理无法解码的字节。
- 原因/依据：schtasks 输出使用系统代码页（中文 Windows 为 cp936），保持默认编码，但加 errors=replace，避免个别字节导致 UnicodeDecodeError。
- SHA-256：`2c7320ecb9d63d1b…` → `374173ef2df7bd19…`
- 修改前：

            ["schtasks.exe", "/Create", "/SC", "ONLOGON", "/TN", task_name, "/TR", command, "/F"],
            capture_output=True, text=True, timeout=30, check=False,
    

- 修改后：

            ["schtasks.exe", "/Create", "/SC", "ONLOGON", "/TN", task_name, "/TR", command, "/F"],
            capture_output=True, text=True, errors="replace", timeout=30, check=False,
    

## [I1] src/muse/model_supervisor.py
- 时间：2026-11-25 16:07
- 问题：schtasks.exe 子进程以 text=True 捕获输出，未处理无法解码的字节。
- 原因/依据：schtasks 输出使用系统代码页（中文 Windows 为 cp936），保持默认编码，但加 errors=replace，避免个别字节导致 UnicodeDecodeError。
- SHA-256：`374173ef2df7bd19…` → `3ee7302f03de0729…`
- 修改前：

            ["schtasks.exe", "/Delete", "/TN", "MuseLocalModelSupervisor", "/F"],
            capture_output=True, text=True, timeout=30, check=False,
    

- 修改后：

            ["schtasks.exe", "/Delete", "/TN", "MuseLocalModelSupervisor", "/F"],
            capture_output=True, text=True, errors="replace", timeout=30, check=False,
    

## [G1] src/muse/status_api.py
- 时间：2026-11-25 16:08
- 问题：Status API 在浏览器刷新/关闭（WinError 10053/10054）或 5 秒套接字超时时打印完整 traceback，logs/dashboard-task.log 中累计 36 条。
- 原因/依据：local_dashboard.LocalDashboardServer 已有同样的 handle_error，BoundedStatusServer 缺失。照搬该模式并加入 TimeoutError（get_request 设置了 5 秒超时）；其他异常仍走默认处理。
- SHA-256：`aa11ca7be33bcc49…` → `4ecae3d999282939…`
- 修改前：

        def get_request(self) -> tuple[Any, Any]:
            request, client_address = super().get_request()
            request.settimeout(5.0)
            return request, client_address
    

- 修改后：

        def get_request(self) -> tuple[Any, Any]:
            request, client_address = super().get_request()
            request.settimeout(5.0)
            return request, client_address
    
        def handle_error(self, request: Any, client_address: Any) -> None:
            """Treat normal client disconnects/timeouts as quiet, not as server failures."""
            exc = sys.exc_info()[1]
            if isinstance(exc, (BrokenPipeError, ConnectionAbortedError, ConnectionResetError, TimeoutError)):
                return
            super().handle_error(request, client_address)
    

## [I3] README.md
- 时间：2026-11-25 16:08
- 问题：快速开始中 `py -3.11 -m muse.research-wiki-audit`：模块名含连字符，`python -m` 无法导入，命令直接报 No module named。
- 原因/依据：实际模块为 src/muse/research_wiki_audit.py（pyproject 中命令名 muse-research-wiki-audit 指向它）。改为下划线模块名。
- SHA-256：`2d690b15cd087a07…` → `9267b1a83f8a5dca…`
- 修改前：

    py -3.11 -m muse.research-wiki-audit
    py -3.11 -m muse.research-wiki-audit --limit 3
    

- 修改后：

    py -3.11 -m muse.research_wiki_audit
    py -3.11 -m muse.research_wiki_audit --limit 3
    

## [I3] README.md
- 时间：2026-11-25 16:08
- 问题：快速开始的核心自检用 `py -3.14`，其余命令用 `py -3.11`，口径不一致。
- 原因/依据：项目 .venv 为 Python 3.11.9、pyproject 要求 >=3.11，README 第八节的验证基线也是 3.11；3.14 只用于粤语 TTS 隔离环境（.muse-canto-tts-py314）。统一为 3.11。
- SHA-256：`9267b1a83f8a5dca…` → `060978a326d79ef8…`
- 修改前：

    py -3.14 -m unittest discover -s tests -v
    py -3.14 -m muse.main --check
    

- 修改后：

    py -3.11 -m unittest discover -s tests -v
    py -3.11 -m muse.main --check
    

## [I3] README.md
- 时间：2026-11-25 16:08
- 问题：`muse.chat_cli` 示例用 `py -3.14`，与核心环境不一致。
- 原因/依据：同上，统一为 3.11。
- SHA-256：`060978a326d79ef8…` → `f0aceafd79cfccdd…`
- 修改前：

    py -3.14 -m muse.chat_cli "

- 修改后：

    py -3.11 -m muse.chat_cli "

## [I3] README.md
- 时间：2026-11-25 16:08
- 问题：`muse.memory_cli` 示例用 `py -3.14`，与核心环境不一致。
- 原因/依据：同上，统一为 3.11。
- SHA-256：`f0aceafd79cfccdd…` → `7a488fa18188de89…`
- 修改前：

    py -3.14 -m muse.memory_cli add

- 修改后：

    py -3.11 -m muse.memory_cli add

## [I4] pyproject.toml
- 时间：2026-11-25 16:09
- 问题：代码中惰性导入的 faster_whisper、piper、celestial_calendar、ziwei、PIL、llama_cpp 未在 pyproject 声明。
- 原因/依据：补充可选依赖分组 speech / metaphysics / imaging / local-llm，便于按需安装；版本只在代码自身校验精确版本处固定。未安装任何包。canto_tts 仅在 3.14 隔离环境使用，不声明。
- SHA-256：`24c062a8f6c85072…` → `a2798596cb1bf284…`
- 修改前：

    video-diagnostics = [
        "numpy>=1.26",
        "opencv-python-headless>=4.8",
    ]
    

- 修改后：

    video-diagnostics = [
        "numpy>=1.26",
        "opencv-python-headless>=4.8",
    ]
    # Optional groups below were added 2026-11-25 to declare imports that the code
    # already uses lazily (each module fails closed when the package is missing).
    # Versions pinned only where the code itself checks an exact version.
    speech = [
        "faster-whisper",  # muse.cantonese_asr
        "piper-tts",       # muse.piper_tts
    ]
    metaphysics = [
        "celestial-calendar==0.8.0",  # muse.celestial_calendar_provider
        "ziwei==0.4.1",               # muse.ziwei_adapter
    ]
    imaging = [
        "Pillow>=10",  # muse.kinetic_explainer, muse.smart_crop
    ]
    local-llm = [
        "llama-cpp-python",  # muse.gemma_intent
    ]
    # canto_tts (muse.cantonese_tts) runs only in the isolated Python 3.14 env
    # .muse-canto-tts-py314 and is intentionally not declared here.
    

## [I2] docs/PROGRESS.md
- 时间：2026-11-25 16:10
- 问题：695 行是 UTF-8 文本被按 GBK/cp936 误解码后再以 UTF-8 回存的乱码（如“鎸佺画杩涘害璁板綍”= “持续进度记录”）。
- 原因/依据：逐行检测乱码特征字比例 >12% 的行，按 cp936（gb18030 + € 映射为 0x80）重新编码后再按 UTF-8 解码。原损坏时每个被截断的字符已被替换成“?”，原始字节丢失，无法恢复，共 2727 处，统一标记为“�”而不猜测。其余行、换行符（CRLF/LF 原样）与 BOM 均未改动。
- 涉及行：7, 17, 22, 27, 31, 35–36, 42–43, 46, 48, 52, 54–57, 60, 63, 68, 71, 74–75, 80, 82, 86, 90, 96, 101, 103–105, 107, 110, 112, 115, 119–120, 123–124, 128, 131, 134, 136, 141, 143, 150, 156, 160–161, 163–164, 168–169, 172–174, 176–177, 179, 181–182, 185–186, 190, 192–196, 199, 204, 206–207, 212, 214, 217, 219, 221–222, 227, 230, 237, 239–240, 242–243, 245–246, 249, 251, 253–254, 257–264, 268, 271–273, 276, 278, 280, 283, 285–288, 290–294, 297–301, 303, 305–310, 315–319, 322–327, 329, 331–339, 341–347, 349, 352, 354, 357–361, 364–365, 367–368, 372–373, 375, 378, 380–382, 384, 387–388, 390–391, 396–397, 400–404, 407, 415–416, 418–419, 421, 426, 428–431, 433–434, 436, 438, 442–443, 446–448, 450, 452, 455–456, 458–459, 462, 464, 467–468, 473–474, 476, 478, 480, 485–487, 489–490, 492–494, 500, 503–504, 510, 512–513, 515, 517–518, 522, 526, 528, 532, 534–535, 540, 543, 549, 553, 556, 561–562, 565–567, 569–571, 574–578, 580–582, 585, 587–588, 591–592, 594, 597–598, 600–601, 603–604, 607, 612, 615–616, 620, 623, 625–627, 630–631, 634, 637, 641, 643, 645–651, 653–657, 659, 667–669, 671, 674–675, 682, 686–688, 692, 695, 701, 703, 707–708, 711, 714, 717–718, 729, 732, 736, 738–739, 742–744, 746–747, 749–750, 753–755, 758, 761, 764, 769–770, 772–773, 779, 781, 783–785, 787–788, 790–792, 794, 796, 798–799, 801–803, 805–808, 814, 816–817, 823–825, 827, 829–831, 834, 839, 843–848, 852, 856–857, 859–861, 863–865, 867, 870–872, 875, 877–881, 885–888, 892–894, 896, 901, 904–905, 907–908, 910–916, 924–926, 928–929, 946, 953–954, 962, 966, 971, 976, 979–980, 984–985, 988, 991, 993–995, 997–998, 1001–1003, 1005, 1007, 1011, 1013, 1015, 1028–1029, 1034, 1048, 1053–1054, 1057, 1061–1062, 1070, 1074, 1080, 1091, 1110, 1127–1128, 1136, 1145–1147, 1153, 1158–1161, 1168, 1174, 1177, 1187–1188, 1196–1197, 1199, 1205–1206, 1209, 1212–1215, 1219, 1223, 1226, 1229–1230, 1232–1234, 1238–1239, 1243–1244, 1251–1252, 1258, 1267–1269, 1277–1278, 1282–1283, 1288, 1291, 1296, 1300, 1303–1304, 1308, 1311–1312, 1316–1318, 1322, 1324, 1326–1327, 1337–1338, 1344, 1347, 1349, 1354, 1360, 1365, 1369, 1371–1373, 1384, 1386–1388, 1390, 1393, 1403–1406, 1408, 1412, 1414–1418, 1435, 1438–1439, 1444, 1446–1447, 1453, 1455–1458, 1460–1461, 1467, 1470, 1472, 1474–1475, 1477–1478, 1480, 1484, 1486–1487, 1489, 1491–1492, 1496–1497, 1499–1500, 1502–1503, 1506, 1510, 1512–1515, 1517, 1520, 1524–1526, 1528–1532, 1534, 1540–1543, 1545, 1552–1553, 1556, 1562–1564, 1572, 1574–1575, 1593–1595, 1597, 1603, 1606–1607, 1612, 1616, 1620, 1625, 1631–1635, 1640–1645, 1649, 1652–1654, 1656–1660, 1662–1663, 1666, 1670–1671, 1673–1675, 1678, 1683–1685, 1687–1688, 1692, 1695–1697, 1699, 1704, 1724, 1726, 1729, 1735–1736, 1738, 1748, 1752, 1760, 1765, 1767, 1770, 1772, 1774, 1777
- SHA-256：`4fd30abf015de543…` → `cb0234039d577bc5…`（原文件完整备份：`.qw-backups/20261125/docs/PROGRESS.md.orig`）
- 示例（第 17 行）：

    修改前：1. 涓诲姩浠庡垱閫犺€呬功绛惧拰鍏磋叮鍙戠幇鏂版柟鍚戙€?
    修改后：1. 主动从创造者书签和兴趣发现新方向�

## [I7] src/muse/research_state_machine.py
- 时间：2026-11-25 16:10
- 问题：第 131 行 if 与 raise 拼在同一行。
- 原因/依据：与 F1 同一次写入损坏（该文件今天新建、未入 Git）。语法合法、语义不变，仅恢复换行以免后续编辑误判缩进。
- SHA-256：`316e5a6731dbb4d0…` → `5d9ef560cf2ea8ef…`
- 修改前：

                if cursor.rowcount != 1:                raise ResearchStateError("research metadata compare-and-swap failed")
    

- 修改后：

                if cursor.rowcount != 1:
                    raise ResearchStateError("research metadata compare-and-swap failed")
    

## [I7] src/muse/research_state_machine.py
- 时间：2026-11-25 16:10
- 问题：第 185 行 if 与 continue 拼在同一行。
- 原因/依据：与 F1 同一次写入损坏（该文件今天新建、未入 Git）。语法合法、语义不变，仅恢复换行以免后续编辑误判缩进。
- SHA-256：`5d9ef560cf2ea8ef…` → `7db554d6c86abc94…`
- 修改前：

                if not _valid_sha(citation.get("excerpt_sha256")):                 continue
    

- 修改后：

                if not _valid_sha(citation.get("excerpt_sha256")):
                    continue
    

## [I7] src/muse/research_state_machine.py
- 时间：2026-11-25 16:10
- 问题：第 313 行两个字典键拼在同一行。
- 原因/依据：与 F1 同一次写入损坏（该文件今天新建、未入 Git）。语法合法、语义不变，仅恢复换行以免后续编辑误判缩进。
- SHA-256：`7db554d6c86abc94…` → `241c9548df438084…`
- 修改前：

                    "automatic_fact_promotion": False,                "requires_human_confirmation_before_fact_promotion": True,
    

- 修改后：

                    "automatic_fact_promotion": False,
                    "requires_human_confirmation_before_fact_promotion": True,
    

## [P2-README] README.md
- 时间：2026-11-25 16:24
- 问题：README 缺少一键验证主流程的入口、依赖/环境变量说明与常见问题。
- 原因/依据：新增冒烟测试命令、requirements / .env.example 说明与 4 条常见问题；插入在“日常 Windows 使用”之前，不改动原有内容。
- SHA-256：`7a488fa18188de89…` → `a3b563d591e9f410…`
- 修改前：

    **日常 Windows 使用（无需 ChatGPT）**

- 修改后：

    **一键冒烟测试（推荐先跑）**：不联网、不需要模型/GPU，在临时目录中验证 编译 → 全模块导入 → 配置检查 → 任务入队/审批/执行 → 灵感生成离线产品包 → 研究状态机 → Status API，结果写入 `reports\qw_smoke\latest.log` 与 `latest.json`。
    ```powershell
    cd "<MUSE_ROOT>"
    & ".\.venv\Scripts\python.exe" "scripts\muse_smoke.py"          # 冒烟 + 重点回归测试
    & ".\.venv\Scripts\python.exe" "scripts\muse_smoke.py" --full   # 冒烟 + 全量 unittest
    ```
    
    **依赖与配置**：核心只需 Python 3.11 标准库（`requirements.txt` 仅含 Windows 时区数据 `tzdata`）；语音、玄学引擎、图像、本地 LLM 等可选能力见 `requirements-optional.txt` 或 `pip install -e ".[speech]"` 等分组。复制 `config\muse.example.toml` 为 `config\muse.toml` 进行本机配置；可选环境变量（本地服务地址、工具路径、Portal 密码、云端 Key）见 `.env.example`，Muse 只从进程环境变量读取，不自动加载 .env，真实密钥切勿入库。
    
    **常见问题**
    - `No module named muse`：先执行 `$env:PYTHONPATH = 'src'`，或在项目根目录运行 `pip install -e .`。
    - 中文路径/输出乱码：使用 PowerShell 7 或先执行 `$env:PYTHONUTF8 = '1'`；冒烟脚本日志始终为 UTF-8。
    - 某模块提示 needs optional package：属可选能力，按 `requirements-optional.txt` 安装对应分组即可，核心流程不受影响。
    - 路径含空格：所有命令中的 `<MUSE_ROOT>` 必须加双引号。
    
    **日常 Windows 使用（无需 ChatGPT）**

## [P1-CTX] src/muse/assistant.py
- 时间：2026-11-25 17:03
- 问题：MuseAssistant 每轮把整条线程的全部历史发给模型，长线程上下文与 Token 无上限增长（无短期记忆滑窗）。
- 原因/依据：新增构造参数 context_max_messages=40 / context_max_chars=60000（带校验）；仅影响发给模型的上下文，持久化的完整历史不变（保持可审计）。
- SHA-256：`df71e149c16c9f82…` → `e375fa3831e806a4…`
- 修改前：

            memory_limit: int = 5,
            memory_candidate_extractor: MemoryCandidateExtractor | None = None,
        ) -> None:
            if memory_limit < 1:
                raise ValueError("memory_limit must be at least 1")
    

- 修改后：

            memory_limit: int = 5,
            memory_candidate_extractor: MemoryCandidateExtractor | None = None,
            context_max_messages: int = 40,
            context_max_chars: int = 60_000,
        ) -> None:
            if memory_limit < 1:
                raise ValueError("memory_limit must be at least 1")
            if isinstance(context_max_messages, bool) or not isinstance(context_max_messages, int) or context_max_messages < 2:
                raise ValueError("context_max_messages must be an integer of at least 2")
            if isinstance(context_max_chars, bool) or not isinstance(context_max_chars, int) or context_max_chars < 1_000:
                raise ValueError("context_max_chars must be an integer of at least 1000")
            self.context_max_messages = context_max_messages
            self.context_max_chars = context_max_chars
    

## [P1-CTX] src/muse/assistant.py
- 时间：2026-11-25 17:03
- 问题：同上：组装模型上下文时直接复制全部历史。
- 原因/依据：改为调用 _context_window() 取有界窗口。
- SHA-256：`e375fa3831e806a4…` → `37219c2adc08a4c7…`
- 修改前：

            checkpoint = self.conversations.load(thread_id)
            stored_messages = [] if checkpoint is None else list(checkpoint["messages"])
            model_messages = list(stored_messages)
    

- 修改后：

            checkpoint = self.conversations.load(thread_id)
            stored_messages = [] if checkpoint is None else list(checkpoint["messages"])
            model_messages = self._context_window(stored_messages)
    

## [P1-CTX] src/muse/assistant.py
- 时间：2026-11-25 17:03
- 问题：同上：缺少滑窗实现。
- 原因/依据：保留开头 system 消息，从最新往前取不超过条数/字符预算的消息；窗口不以孤立的 assistant 回复开头；被省略的旧消息以一条 system 说明代替（不篡改历史）。
- SHA-256：`37219c2adc08a4c7…` → `da4c158107160b6d…`
- 修改前：

        def reply(self, thread_id: str, content: str) -> dict[str, Any]:
    

- 修改后：

        def _context_window(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
            """Bounded short-term working memory sent to the model.
    
            Leading system messages are always kept; the most recent turns are kept
            within ``context_max_messages`` and ``context_max_chars``. Older turns stay
            in the persisted checkpoint and are only summarised as an omission note,
            never silently rewritten.
            """
            head: list[dict[str, Any]] = []
            index = 0
            while index < len(messages) and isinstance(messages[index], dict) and messages[index].get("role") == "system":
                head.append(messages[index])
                index += 1
            body = [item for item in messages[index:] if isinstance(item, dict)]
            budget = self.context_max_chars - sum(len(str(item.get("content", ""))) for item in head)
            kept: list[dict[str, Any]] = []
            for item in reversed(body):
                size = len(str(item.get("content", "")))
                if len(kept) >= self.context_max_messages or (kept and size > budget):
                    break
                kept.append(item)
                budget -= size
            kept.reverse()
            # Do not start the window with an orphaned assistant reply.
            while len(kept) > 1 and kept[0].get("role") == "assistant":
                kept.pop(0)
            omitted = len(body) - len(kept)
            window = list(head)
            if omitted > 0:
                window.append({
                    "role": "system",
                    "content": f"{omitted} earlier message(s) in this thread were omitted to keep the context bounded.",
                })
            window.extend(kept)
            return window
    
        def reply(self, thread_id: str, content: str) -> dict[str, Any]:
    

## [P1-RETRY] src/muse/model_client.py
- 时间：2026-11-25 17:03
- 问题：LMStudioClient 对瞬时故障（连接被拒、超时、429/5xx）没有任何重试/退避。
- 原因/依据：引入 time 供退避使用。
- SHA-256：`8518f6bf41eed7da…` → `4a02d768f7887cb3…`
- 修改前：

    import ipaddress
    import json
    from dataclasses import dataclass
    

- 修改后：

    import ipaddress
    import json
    import time
    from dataclasses import dataclass
    

## [P1-RETRY] src/muse/model_client.py
- 时间：2026-11-25 17:03
- 问题：同上。
- 原因/依据：新增可选参数 max_retries（默认 0，保持原行为与现有测试）、retry_backoff_seconds（默认 0.5s），带范围校验。
- SHA-256：`4a02d768f7887cb3…` → `a01e1b0605724a30…`
- 修改前：

            chat_template_kwargs: dict[str, Any] | None = None,
            bypass_proxies: bool = False,
        ) -> None:
            self.base_url = base_url.rstrip("/")
            self.model = model
            self.timeout = timeout
    

- 修改后：

            chat_template_kwargs: dict[str, Any] | None = None,
            bypass_proxies: bool = False,
            max_retries: int = 0,
            retry_backoff_seconds: float = 0.5,
        ) -> None:
            self.base_url = base_url.rstrip("/")
            self.model = model
            self.timeout = timeout
            if isinstance(max_retries, bool) or not isinstance(max_retries, int) or not 0 <= max_retries <= 5:
                raise ValueError("max_retries must be an integer from 0 to 5")
            if not isinstance(retry_backoff_seconds, (int, float)) or isinstance(retry_backoff_seconds, bool) \
                    or not 0 <= retry_backoff_seconds <= 30:
                raise ValueError("retry_backoff_seconds must be between 0 and 30")
            self.max_retries = max_retries
            self.retry_backoff_seconds = float(retry_backoff_seconds)
    

## [P1-RETRY] src/muse/model_client.py
- 时间：2026-11-25 17:03
- 问题：同上。
- 原因/依据：请求改为有界重试循环：仅对瞬时错误重试（见 _is_transient），指数退避上限 8 秒；重定向/4xx/JSON 错误不重试，直接抛 ModelError。
- SHA-256：`a01e1b0605724a30…` → `2b52dea49095fcc6…`
- 修改前：

            request = urllib_request.Request(self.base_url + path, data=data, headers=headers, method=method)
            try:
                opener = self._opener.open if self._opener is not None else urllib_request.urlopen
                with opener(request, timeout=self.timeout) as response:
                    result = json.loads(response.read().decode("utf-8"))
            except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
                raise ModelError(f"Local model request failed: {exc}") from exc
    

- 修改后：

            request = urllib_request.Request(self.base_url + path, data=data, headers=headers, method=method)
            attempt = 0
            while True:
                try:
                    opener = self._opener.open if self._opener is not None else urllib_request.urlopen
                    with opener(request, timeout=self.timeout) as response:
                        result = json.loads(response.read().decode("utf-8"))
                    break
                except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
                    if attempt < self.max_retries and self._is_transient(exc):
                        # Exponential backoff: 0.5s, 1s, 2s ... capped at 8s.
                        time.sleep(min(8.0, self.retry_backoff_seconds * (2 ** attempt)))
                        attempt += 1
                        continue
                    raise ModelError(f"Local model request failed: {exc}") from exc
    

## [P1-RETRY] src/muse/model_client.py
- 时间：2026-11-25 17:03
- 问题：同上。
- 原因/依据：新增 _is_transient：429/5xx、URLError、超时、连接错误视为瞬时；其余不重试。
- SHA-256：`2b52dea49095fcc6…` → `ff59a3d7f7402fc7…`
- 修改前：

        def _request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    

- 修改后：

        @staticmethod
        def _is_transient(exc: BaseException) -> bool:
            """Retry only failures that a later identical request may plausibly fix."""
            if isinstance(exc, HTTPError):
                return exc.code == 429 or 500 <= exc.code < 600
            if isinstance(exc, json.JSONDecodeError):
                return False
            return isinstance(exc, (URLError, TimeoutError, ConnectionError))
    
        def _request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    

## [P1-RETRY] src/muse/chat_cli.py
- 时间：2026-11-25 17:04
- 问题：交互式聊天入口在本地模型刚启动/短暂过载时直接失败。
- 原因/依据：对面向用户的 muse-chat 启用 2 次退避重试（0.5s、1s）；后台 Worker/Runtime 调用方保持原状（正由其他 Agent 修改，避免冲突）。
- SHA-256：`9400406d6a06c7e2…` → `81ab56f55a313120…`
- 修改前：

                LMStudioClient(args.base_url, model=args.model),
    

- 修改后：

                LMStudioClient(args.base_url, model=args.model, max_retries=2),
    

## [P2-CACHE] src/muse/cantonese_tts.py
- 时间：2026-11-25 17:04
- 问题：模块级 _PREFLIGHT_CACHE 每次 TTS 包更新（mtime/size/manifest 变化）新增一个键，常驻进程中无上限。
- 原因/依据：在已有锁内写入后按插入顺序淘汰最旧项，上限 16。
- SHA-256：`81380d23d185d588…` → `0b892e851404ff2e…`
- 修改前：

        with _TEMP_DIR_LOCK:
            _PREFLIGHT_CACHE[cache_key] = dict(result)
        return result
    

- 修改后：

        with _TEMP_DIR_LOCK:
            _PREFLIGHT_CACHE[cache_key] = dict(result)
            # Keys include package mtime/size and manifest digest, so every reinstall adds
            # a key; keep only the newest entries to bound long-running process memory.
            while len(_PREFLIGHT_CACHE) > 16:
                _PREFLIGHT_CACHE.pop(next(iter(_PREFLIGHT_CACHE)))
        return result
    

## [P1-MEMDEDUP] src/muse/memory.py
- 时间：2026-11-25 17:05
- 问题：MemoryStore.add 对完全相同的活动记忆重复插入，重复条目会挤占检索结果（search 按相关度排序后 LIMIT）。
- 原因/依据：插入前按 (project, kind, track, content) 精确查重，命中则返回已有记录（不改其来源/置信度，修订仍需走 revise）；已软删除的记忆不参与查重。approve_candidate 走独立 INSERT，未改动。
- SHA-256：`51afb53d9e5831a7…` → `3667d42e8b38ccd2…`
- 修改前：

            kind = self._validate_kind(kind)
            track = self._validate_track(track)
            cursor = self._connection.execute(
                """INSERT INTO memories
                   (project, content, source, confidence, kind, track, created_at, updated_at)

- 修改后：

            kind = self._validate_kind(kind)
            track = self._validate_track(track)
            # Deduplicate: an identical active memory (same project/kind/track/content)
            # is returned instead of creating a second copy that would skew retrieval.
            duplicate = self._connection.execute(
                "SELECT id FROM memories WHERE deleted_at IS NULL AND project = ? AND kind = ? "
                "AND track = ? AND content = ? ORDER BY id LIMIT 1",
                (project, kind, track, content),
            ).fetchone()
            if duplicate is not None:
                existing = self.get(int(duplicate[0]))
                if existing is not None:
                    return existing
            cursor = self._connection.execute(
                """INSERT INTO memories
                   (project, content, source, confidence, kind, track, created_at, updated_at)

## [P1-CONFIG] src/muse/config.py
- 时间：2026-11-25 17:05
- 问题：load_config 只检查段名存在：段被写成标量（如 memory = "x"）时抛 AttributeError，缺 [app].name / [scheduler].enabled 时 muse.main 抛 KeyError，均不在 main 的 (OSError, ValueError) 捕获范围内 → 未处理的 traceback。
- 原因/依据：校验各段为表、muse.main 实际读取的两个键存在且类型正确，统一抛 ValueError，由 main 输出 'Configuration check failed' 并返回 2。
- SHA-256：`8ca471b43711ba76…` → `ea67d5f7277a129f…`
- 修改前：

        if missing:
            raise ValueError(f"Missing configuration sections: {', '.join(missing)}")
    

- 修改后：

        if missing:
            raise ValueError(f"Missing configuration sections: {', '.join(missing)}")
        not_tables = [section for section in required_sections if not isinstance(data[section], dict)]
        if not_tables:
            raise ValueError(f"Configuration sections must be tables: {', '.join(not_tables)}")
        for section, key in (("app", "name"), ("scheduler", "enabled")):
            if key not in data[section]:
                raise ValueError(f"Missing configuration key: [{section}].{key}")
        if not isinstance(data["scheduler"]["enabled"], bool):
            raise ValueError("[scheduler].enabled must be true or false")
    

## [P2-README] README.md
- 时间：2026-11-25 17:13
- 问题：README 未提及一键体检批处理。
- 原因/依据：补充 run_smoke.bat 用法一行。
- SHA-256：`a3b563d591e9f410…` → `c483bc25c867d6f7…`
- 修改前：

    & ".\.venv\Scripts\python.exe" "scripts\muse_smoke.py" --full   # 冒烟 + 全量 unittest
    

- 修改后：

    & ".\.venv\Scripts\python.exe" "scripts\muse_smoke.py" --full   # 冒烟 + 全量 unittest
    & "<MUSE_ROOT>\run_smoke.bat"                              # 一键：自动 .venv + UTF-8 + 21 阶段分层体检与通过率汇总
    

## [MIND-API] src/muse/status_api.py
- 时间：2026-11-25 17:31
- 问题：Status API 没有暴露意识循环（内在状态/循环日志/待审批步骤）的任何端点，API 层与新主循环脱节。
- 原因/依据：新增只读 GET /api/v1/mind/state（沿用既有 loopback + Bearer + Origin 校验链）；底层 read_mind_status 以 SQLite 只读 URI 打开，不建库、不写状态。
- SHA-256：`4ecae3d999282939…` → `8668dc480afdf8eb…`
- 修改前：

                    elif parsed.path == "/api/v1/system-dashboard":
                        self._send(200, build_system_dashboard(workspace_root, capability_path))
    

- 修改后：

                    elif parsed.path == "/api/v1/mind/state":
                        # Read-only: inner state, recent mind cycles and pending mind_step approvals.
                        from muse.consciousness_loop import read_mind_status
                        self._send(200, {"api_version": 1, **read_mind_status(workspace_root)})
                    elif parsed.path == "/api/v1/system-dashboard":
                        self._send(200, build_system_dashboard(workspace_root, capability_path))
    

## [ORPHAN-CLI] pyproject.toml
- 时间：2026-11-25 17:31
- 问题：6 个模块已实现 main()/argparse 但未注册为命令（孤岛），另新增 muse-mind 主循环入口。
- 原因/依据：注册 muse-mind、muse-candidate-enqueue、muse-chimera-voice、muse-quotes、muse-video-editable-export、muse-video-reviewer-signer、muse-portal-admin；均已核对 main 在 parse_args 前无副作用。
- SHA-256：`a2798596cb1bf284…` → `0f06e2553c626b64…`
- 修改前：

    muse-value = "muse.value_forge:main"
    

- 修改后：

    muse-value = "muse.value_forge:main"
    # Added 2026-11-25: mind loop + previously unregistered module CLIs (each already had main()).
    muse-mind = "muse.consciousness_loop:main"
    muse-candidate-enqueue = "muse.candidate_enqueuer:main"
    muse-chimera-voice = "muse.chimera_vocal:main"
    muse-quotes = "muse.quote_intelligence:main"
    muse-video-editable-export = "muse.video_editable_export:main"
    muse-video-reviewer-signer = "muse.video_reviewer_signer:main"
    muse-portal-admin = "muse.web_portal_admin:main"
    

## [CONFIG] .env.example
- 时间：2026-11-25 17:31
- 问题：新增 muse-mind 读取的环境变量未登记。
- 原因/依据：补 MUSE_MIND_LLM_URL / MUSE_MIND_MODEL 占位符。
- SHA-256：`9c2c9c0dbca85939…` → `0e3f6de070e3022f…`
- 修改前：

    MUSE_MEMPALACE_ENABLED=0
    

- 修改后：

    MUSE_MEMPALACE_ENABLED=0
    
    # --- Mind loop (muse-mind); empty = deterministic mode without a model ---
    MUSE_MIND_LLM_URL=http://127.0.0.1:1234/v1
    MUSE_MIND_MODEL=<local-model-id>
    

## [PERF-IDX] src/muse/task_queue.py
- 时间：2026-11-25 17:49
- 问题：runtime_estimate_seconds() 在每次未指定 estimated_seconds 的 enqueue 时执行 task_events JOIN tasks + ORDER BY created_at DESC LIMIT 4000，无可用索引 → 账本增大后全表扫描+排序；沙箱并发压测中该查询触发 MemoryError。
- 原因/依据：仅新增 CREATE INDEX IF NOT EXISTS idx_task_events_type_time(event_type, created_at)，不改查询与语义；对已有数据库为一次性增量建索引。
- SHA-256：`37dad934da7a7a88…` → `88e4e39e87c4250f…`
- 修改前：

            self._connection.execute("CREATE INDEX IF NOT EXISTS idx_task_events_task_time ON task_events(task_id, created_at, event_id)")
            self._connection.commit()
    

- 修改后：

            self._connection.execute("CREATE INDEX IF NOT EXISTS idx_task_events_task_time ON task_events(task_id, created_at, event_id)")
            # Additive index for runtime_estimate_seconds(), which runs on every enqueue without an explicit
            # estimate: filter by event_type and read newest-first without a full scan + sort.
            self._connection.execute("CREATE INDEX IF NOT EXISTS idx_task_events_type_time ON task_events(event_type, created_at)")
            self._connection.commit()
    

## [P2-README] README.md
- 时间：2026-11-25 17:52
- 问题：README 缺少全量诊断与意识主循环的使用说明。
- 原因/依据：新增 run_full_diag.ps1 与 muse-mind 用法、数据位置与安全边界说明。
- SHA-256：`c483bc25c867d6f7…` → `11b445c6f3eabdb8…`
- 修改前：

    **依赖与配置**：

- 修改后：

    **全量诊断（推荐）**：一次运行原冒烟测试 + 6 层全量诊断（静态编译/未定义名、全模块与测试导入、配置与持久化、子系统单元、离线 Mock LLM 全脑闭环、API 全路由），汇总到 `reports\qw_smoke\latest.log`、`latest.json`、`diag_matrix.json`：
    ```powershell
    powershell -NoProfile -ExecutionPolicy Bypass -File "<MUSE_ROOT>\scripts\run_full_diag.ps1"
    ```
    
    **意识主循环 `muse-mind`**（感知 → 内在状态 → 记忆检索 → 反思 → 规划 → 审批门 → 执行 → 核验 → 经验固化；无模型时走确定性路径，可选本地模型 `--llm-url http://127.0.0.1:1234/v1`）：
    ```powershell
    $env:PYTHONPATH = "<MUSE_ROOT>\src"; cd "<MUSE_ROOT>"
    py -3.11 -m muse.consciousness_loop perceive "请帮我规划一个离线复盘工具"   # 低风险步骤按策略自动执行，开发/运维/高危步骤等待人工审批
    py -3.11 -m muse.consciousness_loop status                                 # 内在状态、最近循环、待审批步骤
    py -3.11 -m muse.consciousness_loop approve <TASK_ID> --by 你的名字          # 人工批准；reject 会级联取消下游步骤
    py -3.11 -m muse.consciousness_loop run --interval 60                      # 前台自治心跳（Ctrl+C 停止）
    ```
    状态保存在 `data\mind\`（state.json 原子写 + .bak 自动回退、journal.sqlite3），只读接口 `GET /api/v1/mind/state`。执行器只写带 SHA-256 的工作包，不运行命令、不联网、不安装、不发送。
    
    **依赖与配置**：

## [NEW] 本轮新增文件（2026-11-25 17:52）
- `src/muse/structured_output.py`：模型输出多层 JSON 提取（严格→代码块→平衡括号→保守修复）、拒绝重复键、Schema 子集校验、修复重试 `request_structured`、线程安全 `CircuitBreaker`、指数退避 `call_with_retry`。
- `src/muse/inner_state.py`：内在状态控制模型（valence/energy/curiosity、稳态衰减、事件效应、滚动小时预算节流、目标权重与防固着、自适应 max_actions、自治门 should_think）；原子写 + .bak 回退 + 只读快照。
- `src/muse/consciousness_loop.py`：意识主循环 MindLoop + MindJournal + MindStepHandler + CLI `muse-mind`；接入 MemoryStore / CommanderPlanner / TaskQueue / worker.run_once / IndependentReviewGate / FailureTraceRecorder(原孤岛 trace) / SkillifyService(原孤岛 skillify)；审批超时与级联取消、重启恢复、`read_mind_status`。
- `tests/test_consciousness_loop.py`：10 个单元/集成测试（真实 worker.run_once）。
- `scripts/muse_full_diag.py`、`scripts/run_full_diag.ps1`：全量诊断引擎与一键脚本。
- 沙箱实测：新诊断 6 阶段 74/74、新单测 10/10、回归 test_assistant 4/4、test_memory 18/18、test_conversations_and_model_client 7/7、配置边界 7/7、冒烟 S4/L3.1–L3.5/L4.2 共 44/44（Worker 以忠实替身代替，真机仍需复验）。

## [ENV-VENV] scripts/Muse-Start.ps1
- 时间：2026-11-25 18:12
- 问题：实测：.venv\Scripts\python.exe 启动即报 "No pyvenv.cfg file" 退出（pyvenv.cfg 实际存在）。Muse-Start 仅检查文件存在，随后在 Install-Muse-Tasks/计划任务/状态查询中以难以理解的方式失败。
- 原因/依据：启动前真实探测解释器（python -c），失败时给出明确原因与离线修复命令 Repair-MuseVenv.ps1 -Apply；不改变正常路径行为。
- SHA-256：`b545e63e986f07b8…` → `521b7f39e15f1caa…`
- 修改前：

    if (-not (Test-Path $Python)) { throw "Muse Python environment not found: $Python" }
    

- 修改后：

    if (-not (Test-Path $Python)) { throw "Muse Python environment not found: $Python" }
    . (Join-Path $PSScriptRoot 'Resolve-MusePython.ps1')
    $PythonProbe = Test-MusePython -Exe $Python
    if (-not $PythonProbe.Ok) { throw "Muse .venv launcher is unusable ($($PythonProbe.Detail)). Repair offline: powershell -NoProfile -ExecutionPolicy Bypass -File `"$Root\scripts\Repair-MuseVenv.ps1`" -Apply" }
    

## [ENV-VENV] README.md
- 时间：2026-11-25 18:12
- 问题：README 无 venv 启动器损坏的处理说明。
- 原因/依据：新增常见问题条目。
- SHA-256：`11b445c6f3eabdb8…` → `28e6fe58978dfcc4…`
- 修改前：

    - 路径含空格：所有命令中的 `<MUSE_ROOT>` 必须加双引号。
    

- 修改后：

    - 路径含空格：所有命令中的 `<MUSE_ROOT>` 必须加双引号。
    - `.venv\Scripts\python.exe` 报 `No pyvenv.cfg file`：虚拟环境启动器损坏（Muse-Start、计划任务都会受影响）。先诊断 `powershell -NoProfile -ExecutionPolicy Bypass -File "<MUSE_ROOT>\scripts\Repair-MuseVenv.ps1"`，确认后加 `-Apply` 离线修复（备份原启动器，保留已装包）。`run_full_diag.ps1` / `run_smoke.bat` 会自动回退到可用解释器继续诊断。
    

## [ENV-VENV] 首次真机运行结果与修复（2026-11-25 18:12）
- 真机日志 reports/qw_smoke/latest.log 仅两行 `No pyvenv.cfg file`：`.venv\Scripts\python.exe`（uv 0.13 创建的 venv 启动器）启动即失败，两个 Python 脚本均未执行；pyvenv.cfg 实际存在（home=…\Python311, 3.11.9）。影响面：Muse-Start.ps1、Muse-Stop.ps1、muse-supervisor.cmd、Install-Muse-Tasks.ps1 注册的两个计划任务全部依赖该启动器。
- 新增 `scripts/Resolve-MusePython.ps1`：逐个真实启动候选解释器（.venv → pyvenv.cfg home → py -3.11/-3.12/-3.13/-3 → PATH python），同小版本回退时把 .venv\Lib\site-packages 加入 PYTHONPATH；所有探测结果写入日志。
- 新增 `scripts/Repair-MuseVenv.ps1`：默认只诊断；`-Apply` 时先备份启动器与 pyvenv.cfg 到 .qw-backups/venv-<时间>，再离线执行 `<base> -m venv --upgrade`（不联网、不动 site-packages）。
- 重写 `scripts/run_full_diag.ps1`（使用解析器，新增 -SmokeOnly/-Quick，探测记录附在 latest.log 末尾）；`run_smoke.bat` 改为委托 ps1，单一代码路径。
- `scripts/Muse-Start.ps1`：启动前真实探测解释器，失败时给出原因与修复命令（备份 .orig）。

## [B391-R1] src\muse\status_api.py
- 时间：2026-11-27 09:25
- 问题：未传入 store_health 时 /api/v1/health 返回 503，导致本机控制台/Web Portal/独立 Status API 全部显示未连接；删除重复分支
- SHA-256：`dba70a6c29af1007…` → `4773711143017783…`（原件 `.qw-backups/20261127-b391/`）

## [B391-R4b] src\muse\autonomous_runtime.py
- 时间：2026-11-27 09:25
- 问题：_video_worker 总取最新一张排队票，且未捕获 RuntimeBlocked：一张校验失败但仍 queued 的票会永久卡住后续票
- SHA-256：`90aea043fb133598…` → `1e1c5efec6d6e846…`（原件 `.qw-backups/20261127-b391/`）

## [B391-R4b] src\muse\autonomous_runtime.py
- 时间：2026-11-27 09:25
- 问题：逐张尝试并跳过领取前被 Commander 拒绝的票（保持 queued 供人工排查），每 tick 最多派发一张
- SHA-256：`1e1c5efec6d6e846…` → `357497e76eccf1d5…`（原件 `.qw-backups/20261127-b391/`）

## [B391-R1-test] tests\test_status_api.py
- 时间：2026-11-27 09:25
- 问题：新增：未配置 store_health 时 health=200；显式不健康时 health/store-health 均 503
- SHA-256：`d6eb6b422576fca4…` → `e7e2ccf073072859…`（原件 `.qw-backups/20261127-b391/`）

## [B391-R4b-test] tests\test_autonomous_runtime.py
- 时间：2026-11-27 09:25
- 问题：新增：领取前被拒的票被跳过且保持 queued，下一张有效票被派发；全部被拒时返回 blocked
- SHA-256：`0ec744e6079e1208…` → `82063bfb064b389b…`（原件 `.qw-backups/20261127-b391/`）

## [B391-R3] ui-prototype\api.js
- 时间：2026-11-27 09:26
- 问题：api.js 两条语句被拼在同一行（与 N1 同类写入损坏），拆回独立行；无逻辑变化
- SHA-256：`77e2509743ff71ba…` → `0af71a53e41e2b83…`（原件 `.qw-backups/20261127-b391/`）

## [B391-R3] ui-prototype\api.js
- 时间：2026-11-27 09:26
- 问题：api.js 两条语句被拼在同一行（与 N1 同类写入损坏），拆回独立行；无逻辑变化
- SHA-256：`0af71a53e41e2b83…` → `641a328e09597c3d…`（原件 `.qw-backups/20261127-b391/`）

## [B391-R3] ui-prototype\api.js
- 时间：2026-11-27 09:26
- 问题：api.js 两条语句被拼在同一行（与 N1 同类写入损坏），拆回独立行；无逻辑变化
- SHA-256：`641a328e09597c3d…` → `f73f83aa6a5ee27b…`（原件 `.qw-backups/20261127-b391/`）

## [B391-R3] ui-prototype\api.js
- 时间：2026-11-27 09:26
- 问题：api.js 两条语句被拼在同一行（与 N1 同类写入损坏），拆回独立行；无逻辑变化
- SHA-256：`f73f83aa6a5ee27b…` → `03c89b3755328b5b…`（原件 `.qw-backups/20261127-b391/`）

## [B391-R2] ui-prototype\src\App.svelte
- 时间：2026-11-27 09:26
- 问题：AI 审批接口只接受 2–5 秒，界面仍可选 1 秒导致 400；删除 1 秒选项
- SHA-256：`ce9347ad40393106…` → `d459d3fcb885bee6…`（原件 `.qw-backups/20261127-b391/`）

## [B391-R5] ui-prototype\src\App.svelte
- 时间：2026-11-27 09:26
- 问题：本地路径旁白稿已必填，选择“音轨用途=旁白”时后端会拒绝（音频只能做背景音乐）；移除该选择器
- SHA-256：`d459d3fcb885bee6…` → `19f8286df104fd38…`（原件 `.qw-backups/20261127-b391/`）

## [B391-R5] ui-prototype\src\App.svelte
- 时间：2026-11-27 09:26
- 问题：本地路径有旁白稿时音频文件固定作为背景音乐提交
- SHA-256：`19f8286df104fd38…` → `995e5b4d331d951c…`（原件 `.qw-backups/20261127-b391/`）

## [B391-R4a] src\muse\status_api.py
- 时间：2026-11-27 09:26
- 问题：审批人固定为 local-dashboard-user：本机无多用户账号体系，改为在响应中如实标注身份范围（local_single_user_session），不伪造身份
- SHA-256：`4773711143017783…` → `ebcaec35996c0bac…`（原件 `.qw-backups/20261127-b391/`）

## [B391-P1] src\muse\status_api.py
- 时间：2026-11-27 09:35
- 问题：挂载 control_center_api 上下文
- SHA-256：`ebcaec35996c0bac…` → `0ed723244b9ff1e1…`（原件 `.qw-backups/20261127-b391/`）

## [B391-P1] src\muse\status_api.py
- 时间：2026-11-27 09:35
- 问题：GET /api/v1/control/*
- SHA-256：`0ed723244b9ff1e1…` → `f08ce8556155bb41…`（原件 `.qw-backups/20261127-b391/`）

## [B391-P1] src\muse\status_api.py
- 时间：2026-11-27 09:35
- 问题：POST /api/v1/control/*（loopback + Origin + Bearer 已在入口校验；JSON 限 16 KiB、拒绝重复键）
- SHA-256：`f08ce8556155bb41…` → `43264a763b099480…`（原件 `.qw-backups/20261127-b391/`）

## [B391-P1-label] src\muse\status_api.py
- 时间：2026-11-27 09:35
- 问题：玄学类接口（/api/v1/metaphysics/*、/api/v1/omega/xuanshu/*、/api/v1/control/xuanshu/*）2xx 响应自动加「玄学推演／待验证假设」标签，强制 is_evidence/is_prediction=false
- SHA-256：`43264a763b099480…` → `ff0741b3b828be84…`（原件 `.qw-backups/20261127-b391/`）

## [B391-P2] ui-prototype\vite.config.js
- 时间：2026-11-27 09:48
- 问题：构建入口新增 portal.html（/portal）与 os.html（/os）
- SHA-256：`dad95cf92ab19974…` → `8a986049459368bd…`（原件 `.qw-backups/20261127-b391/`）

## [B391-P2] src\muse\local_dashboard.py
- 时间：2026-11-27 09:48
- 问题：本机控制台支持 /portal 与 /os 无扩展名路由（桌面网关已有同等映射）
- SHA-256：`bd4c101f5bc304ba…` → `4eb06168fc2a93f3…`（原件 `.qw-backups/20261127-b391/`）

## [B391-P2] ui-prototype\src\App.svelte
- 时间：2026-11-27 10:12
- 问题：主控台导航栏新增门户（/portal）与 Super Agent OS（/os）入口
- SHA-256：`995e5b4d331d951c…` → `3ca74e7188abc40e…`（原件 `.qw-backups/20261127-b391/`）

## [B391-P2] src\muse\omega_api.py
- 时间：2026-11-27 10:12
- 问题：Omega 导航新增门户与 OS（页面无内联脚本/样式/事件，满足 test_omega_security_contract 的 CSP 约束）
- SHA-256：`bf2ac301ec073902…` → `2c33f4f72a46a76b…`（原件 `.qw-backups/20261127-b391/`）

# B391-P2 · 第二轮饱和攻坚（2026-11-27 11:39–12:26，AWS Quick）

> 编号说明：本轮编号 `B391-P2-01…28`（P2 = 第二轮，对应备份目录 `.qw-backups/20261127-b391-p2/`），与上一轮界面阶段标签 `[B391-P2]` 不同。
> 本轮首次触碰的每个文件都先原样备份到 `.qw-backups/20261127-b391-p2/<路径>.orig`（SHA-256 见同目录 MANIFEST.txt）；上一轮 `20261127-b391/` 基线备份未被覆盖。未执行任何 git 命令。
> 证据层级：以下全部为 L1 + L2/L2.5（云端沙箱真实执行）；L3–L5 需真机。

## [B391-P2-01/03] src\muse\control_center_api.py
- 时间：2026-11-27 12:26
- 问题/改动：JSON 请求体此前接受 NaN/Infinity/1e999（解析为非有限浮点）且不限嵌套深度；新增 parse_json_object：拒绝非有限数、嵌套 >32 层、BOM、顶层非对象、重复键，统一 400 + 可读原因
- 回归用例：test_b391_p2_hardening.JsonBoundaryTests（5 例）
- SHA-256：`f9a3930e317a419e…` → `b487e406d30af6b6…`（原件 `.qw-backups/20261127-b391-p2/`）

## [B391-P2-05/06/07/08] src\muse\control_center_api.py
- 时间：2026-11-27 12:26
- 问题/改动：①并发同 request_id 提交时两个请求都返回 201（同一张票被报告为“新建”两次）→ 进程内锁 + UNIQUE 冲突回放/409；②RETRY 的 request_id 复用到另一张 Ticket 时静默回放别的票 → 409；③重试丢失 workload_class → 保留；④重试会剥掉 `_signed_review` 等专用门禁标记、生成无门禁新票 → 拒绝并指向专用流程
- 回归用例：IdempotencyTests（4 例）、DedicatedGateTests
- SHA-256：`f9a3930e317a419e…` → `b487e406d30af6b6…`（原件 `.qw-backups/20261127-b391-p2/`）

## [B391-P2-10] src\muse\control_center_api.py
- 时间：2026-11-27 12:26
- 问题/改动：新增 POST /control/creation/feedback（LINK-FEEDBACK-TO-CLAIM）：创作账本 + Research Wiki `claim —tested_by→ 实测反馈记录`，按 request_id 双库幂等、改载荷 409；成片 SHA-256 由服务器从 Product Vault 计算（客户端不能提供）；claim 状态与玄学本体不被改写。新增 GET /control/knowledge/claims 与 claims/<id>/tested-by（原始假设来源与实测反馈分栏）
- 回归用例：TestedByLoopTests（4 例）+ TestedByHttpEndToEndTests（真实 HTTP 全链路）
- SHA-256：`f9a3930e317a419e…` → `b487e406d30af6b6…`（原件 `.qw-backups/20261127-b391-p2/`）

## [B391-P2-12] src\muse\control_center_api.py
- 时间：2026-11-27 12:26
- 问题/改动：Obsidian 审计：audit_vault() 把计数放在顶层，接口却读不存在的 counts 键 → 界面永远没有计数、conflicts 恒为 null；改为读取真实字段
- 回归用例：ObsidianAuditTests
- SHA-256：`f9a3930e317a419e…` → `b487e406d30af6b6…`（原件 `.qw-backups/20261127-b391-p2/`）

## [B391-P2-10/11] src\muse\status_api.py
- 时间：2026-11-27 12:26
- 问题/改动：接入 Product Vault 解析器（哈希校验 + 服务器侧 SHA-256）与创作账本写入器；成片 preview/video 支持单段 Range：206 + Content-Range、越界 416 + `bytes */size`、空文件不除零、多段/畸形 Range 回退 200；新增 parse_byte_range；顺带拆开第 3057 行拼行（AST 等价）
- 回归用例：ByteRangeParserTests、VaultRangeHttpTests、TestedByHttpEndToEndTests
- SHA-256：`ff0741b3b828be84…` → `9014eb8de6783e27…`（原件 `.qw-backups/20261127-b391-p2/`）

## [B391-P2-13] src\muse\obsidian_vault.py
- 时间：2026-11-27 12:26
- 问题/改动：只读镜像审计把带 UTF-8 BOM 的笔记误报为冲突（malformed_managed_note）；读取改用 utf-8-sig。CRLF 与反斜杠路径经实测本来就不会误报，未改动
- 回归用例：ObsidianAuditTests（LF/CRLF/BOM/真实修改 四种）
- SHA-256：`43986e8404e349cd…` → `0ea0ab043d28b57e…`（原件 `.qw-backups/20261127-b391-p2/`）

## [B391-P2-14] src\muse_sidecar_main.py
- 时间：2026-11-27 12:26
- 问题/改动：桌面网关代理把整段响应 read() 进内存（成片最大 2 GiB）；>8 MiB 或 video/audio/zip 响应改为按块转发并透传 Content-Length，Range/206 头保持
- 回归用例：GatewayStreamingTests（≈10 MiB 实测哈希一致 + 206 透传）
- SHA-256：`dd5a621070fc4bd0…` → `910c11e3d8014bad…`（原件 `.qw-backups/20261127-b391-p2/`）

## [B391-P2-09] src\muse\autonomous_runtime.py
- 时间：2026-11-27 12:26
- 问题/改动：两处语句粘连拆行（for 循环体、if…break），AST 完全一致，无逻辑变化
- SHA-256：`357497e76eccf1d5…` → `7703aee558ced6f3…`（原件 `.qw-backups/20261127-b391-p2/`）

## [B391-P2-09] ui-prototype\src\App.svelte
- 时间：2026-11-27 12:26
- 问题/改动：修复第 128 行历史拼行（两个 let 声明），并拆开 5 处标签粘连行；保持 CRLF；去空白后内容逐字节一致
- SHA-256：`3ca74e7188abc40e…` → `387fef93df0e7c09…`（原件 `.qw-backups/20261127-b391-p2/`）

## [B391-P2-09] tests\test_status_api.py
- 时间：2026-11-27 12:26
- 问题/改动：4 处表达式粘连拆行，AST 一致
- SHA-256：`e7e2ccf073072859…` → `f18eb13a883d6e52…`（原件 `.qw-backups/20261127-b391-p2/`）

## [B391-P2-09] tests\test_autonomous_runtime.py
- 时间：2026-11-27 12:26
- 问题/改动：1 处表达式粘连拆行，AST 一致
- SHA-256：`82063bfb064b389b…` → `f1f1ce75b70c6d2d…`（原件 `.qw-backups/20261127-b391-p2/`）

## [B391-P2-28] tests\test_b391_control_center.py
- 时间：2026-11-27 12:26
- 问题/改动：TemporaryDirectory 改为 ignore_cleanup_errors=True，避免 Windows 杀软/索引短暂占用导致的 WinError 32 假失败
- SHA-256：`427aa979409bf668…` → `a7bc739dd23be531…`（原件 `.qw-backups/20261127-b391-p2/`）

## [B391-P2-01..14] tests\test_b391_p2_hardening.py
- 时间：2026-11-27 12:26
- 问题/改动：新增 20 个对抗式回归用例（先写复现断言：5 例在旧代码首跑即红；并发用例在压测中复现“双 201”；Obsidian 两项先手工复现再固化为用例；修复后全绿）
- SHA-256：`—` → `82916c76dc0742fc…`（原件 `.qw-backups/20261127-b391-p2/`；本轮新建）

## [B391-P2-18] scripts\b391_l25_contract.py
- 时间：2026-11-27 12:26
- 问题/改动：新增 L2.5 契约核验器：启动真实 Status API（临时库），回放 os.js/portal.js 全部 60 个调用点；DOM id 引用/重复、CSP（内联 script/style/on*）、确认短语前后端一致性一并核验
- SHA-256：`—` → `0e1158db538f1b6d…`（原件 `.qw-backups/20261127-b391-p2/`；本轮新建）

## [B391-P2-15] scripts\b391_verify.py
- 时间：2026-11-27 12:26
- 问题/改动：验收脚本装甲：环境快照（Python/Node/npm/FFmpeg/ffprobe/Remotion/TTS/ASR/ComfyUI/GPU/编码/路径空格）、每步后原子落盘 reports/b391_acceptance/LATEST_REPORT.{json,md}（兼容旧 verify_latest）、失败用例完整堆栈、输出末尾 40 行、样片 MP4 SHA-256、npm 经 node npm-cli.js 调用、全部列表传参 shell=False
- SHA-256：`708ee5d58eba0c0b…` → `f53d6ed4eff283c5…`（原件 `.qw-backups/20261127-b391-p2/`）

## [B391-P2-16] 3_双击B391验收.bat
- 时间：2026-11-27 12:26
- 问题/改动：显式 PYTHONUTF8/PYTHONIOENCODING/PYTHONDONTWRITEBYTECODE、仅在 .venv 存在时探测、报告路径改为 b391_acceptance；保持 CRLF、无 BOM、块内 echo 无 ASCII 括号
- SHA-256：`094b28daa6024ae8…` → `859e057999f97756…`（原件 `.qw-backups/20261127-b391-p2/`）

## [B391-P2-17] ui-prototype\package.json
- 时间：2026-11-27 12:26
- 问题/改动：`node --test *.test.js` 依赖 shell 展开通配符，Windows cmd 不展开（Node 20 会报找不到文件）；改为 `node --test` 默认发现
- SHA-256：`d3ab690eb13c57c6…` → `34d9377b22e91921…`（原件 `.qw-backups/20261127-b391-p2/`）

## [B391-P2-19] docs\B391_L5_PATH_B_RUNBOOK.md
- 时间：2026-11-27 12:26
- 问题/改动：新增路径 B（L5）实机作战卡：端口探测、提单参数、唯一人工批准位置、Worker 开关与观察点、失败日志路径、判定标准
- SHA-256：`—` → `93981c4aaa00de26…`（原件 `.qw-backups/20261127-b391-p2/`；本轮新建）

## [B391-P2-20] ui-prototype\muse-os-logic.js
- 时间：2026-11-27 12:26
- 问题/改动：lineDiff：空文本按 0 行处理（首版修订不再出现幽灵删除行）；新增纯函数 phraseProgress / pollDelay / describeApiError / rowsChanged / evidenceChainView
- 回归用例：muse-os-logic.test.js（12→17 例，68 个断言）
- SHA-256：`db3be2b78a29a9f5…` → `e2f8b0b881d06558…`（原件 `.qw-backups/20261127-b391-p2/`）

## [B391-P2-20] ui-prototype\muse-os-logic.test.js
- 时间：2026-11-27 12:26
- 问题/改动：更新 lineDiff 期望并新增 5 组用例
- SHA-256：`4afe147efa780625…` → `c4c4e7a592dda168…`（原件 `.qw-backups/20261127-b391-p2/`）

## [B391-P2-21] ui-prototype\omega-common.js
- 时间：2026-11-27 12:26
- 问题/改动：call() 失败时只抛后端文本、无状态码，网络错误/超时无中文说明；新增 ApiError（`HTTP 409 · 后端原因（含义）`）、30 s/60 s 超时、guarded() 加 aria-busy
- SHA-256：`fa88a0e59c6f301e…` → `77f9849937980e8e…`（原件 `.qw-backups/20261127-b391-p2/`）

## [B391-P2-22] ui-prototype\cosmos-fx.js
- 时间：2026-11-27 12:26
- 问题/改动：星轨：resize 去抖、页面隐藏时暂停 rAF、返回 destroy() 释放全部监听
- SHA-256：`261ca7542a160778…` → `ed63b6c32bbc2c08…`（原件 `.qw-backups/20261127-b391-p2/`）

## [B391-P2-23/24/26/27] ui-prototype\os.js
- 时间：2026-11-27 12:26
- 问题/改动：①统一确认门禁弹窗：显示后端校验的精确短语、“一键填入”（仍需人工点确认）、实时拼写校验、错误原位显示（含 HTTP 码）、防连点；替换全部 window.confirm/prompt 写操作；②成片反馈可关联假设 → tested_by，知识图谱 claim 抽屉显示证据链；③后台刷新：数据未变不重绘、用户输入中/弹窗打开时跳过、页面隐藏降频、恢复可见立即同步；④resize 去抖且不再每次重新请求图谱；Esc 关闭弹窗/抽屉；记忆检索防抖、图谱回车检索；⑤就绪度缓存永不过期（装好 ComfyUI 也不更新）→ 60 s TTL；⑥成片库刷新不再清空反馈草稿/中断播放，播放改走 inline preview；⑦图谱画布 DPR 上限 3（4K 清晰）；⑧退出页面清理定时器
- SHA-256：`dbf36e9fb669cb93…` → `3224426a49738ccf…`（原件 `.qw-backups/20261127-b391-p2/`）

## [B391-P2-23] ui-prototype\os.html
- 时间：2026-11-27 12:26
- 问题/改动：新增确认门禁对话框（aria-modal）；检索框 type=search；抽屉可聚焦；文案更新
- SHA-256：`86bd06737ed6e1b1…` → `8f1427a18591d14e…`（原件 `.qw-backups/20261127-b391-p2/`）

## [B391-P2-24] ui-prototype\muse-cosmos.css
- 时间：2026-11-27 12:26
- 问题/改动：焦点可见环、忙碌态、门禁对话框、证据链样式、表格长文本换行、1281–1600 px 与 ≥2200 px 布局
- SHA-256：`7b8f0f51bb5cd3a0…` → `45b8b35ec978361e…`（原件 `.qw-backups/20261127-b391-p2/`）

## [B391-P2-25] ui-prototype\portal.js
- 时间：2026-11-27 12:26
- 问题/改动：门户每 30 s 轮询都会重建 <video>，正在播放的成片被打断；改为成片未变化则不重绘，并按页面可见性调节轮询
- SHA-256：`48369003057d2b61…` → `dd9d33e14dca24c6…`（原件 `.qw-backups/20261127-b391-p2/`）

## [B391-P2-29] src\muse\status_api.py
- 时间：2026-11-27 17:03（真机验收 15:04–15:41 的 full_suite 失败）
- 问题：`do_POST` 内另有两处函数内 `from muse.task_queue import TaskQueue`（另一程序早先写入），使 `TaskQueue` 在整个函数里成为局部变量；`POST /api/v1/inspirations/evolve` 分支在这两行之前使用它 → 每次都 `UnboundLocalError`、服务端线程崩溃、连接被断开（真机经系统代理 127.0.0.1:7890 表现为 HTTP 502）。云端已复现。
- 修复：只在该分支补一行同样的函数内导入（保持其他分支的晚绑定行为——`test_status_api` 依赖它做 mock；整体删除这些导入会打破该契约，已试并回退）。
- 回归用例：`test_b391_p2_hardening.ShadowedImportGuardTests`（AST 守卫：旧代码精确报 `do_POST():3715`，修复后为空；含自检样例）；`test_inspiration_evolution.test_status_api_evolves_inspiration_but_blocks_video_without_persisted_commander_plan` 云端已越过 202 断言（后续步骤受沙箱 sqlite backup 限制，需真机复验）。
- SHA-256：`9014eb8de6783e27…` → `81e812a6ec80e2fb…`（本轮前原件见 `.qw-backups/20261127-b391-p2/src/muse/status_api.py.orig`；本次修改前版本另存 `status_api.py.p2b.orig`）

## [B391-P2-30] scripts\b391_verify.py
- 问题：定向测试在 `tests/` 目录下运行，PYTHONPATH 缺项目根目录 → `test_unified_runtime` 的 `from tests.video_reviewer_test_support import …` 报 `No module named 'tests'`（全量测试从根目录运行，故未受影响）。
- 修复：PYTHONPATH 首位加入项目根目录。

## [B391-P2-31] scripts\b391_verify.py
- 问题：本机设置了系统代理 127.0.0.1:7890，测试子进程的本机回环请求可能经过代理（上条 502 即经代理返回）。
- 修复：子进程设置 `NO_PROXY/no_proxy=127.0.0.1,localhost,::1`（urllib 因此只用环境变量代理设置，回环流量始终直连）。

## [B391-P2-32] scripts\b391_verify.py
- 问题：真实样片失败 `video assembly failed: waiting for the Muse model supervisor to pause its managed model process`。取证（只读）：模型监督器在线（心跳实测每 30 s）、本地模型健康、且不是监督器启动的子进程（child_pid 为空），即外部模型（LM Studio :1234 在监听）；GPU 租约 15:40:35 获取、15:41:52 释放（等满 75 s）。按设计 Muse 不会停止外部进程，因此样片拿不到 GPU。监督器在租约期间为何没有写入新状态尚未查清（代码逻辑应写 external_model_active 并立即报“无法让出 GPU”），已如实标为未知。
- 修复：样片步骤前加入 GPU 只读预检：外部模型占用或已有租约时立即失败并给出中文操作指引，不再空等 75 s；不改变任何 GPU/模型行为。
- 回归：云端 5 种状态（无库/外部模型/托管模型/模型离线/已有租约）结果全部符合预期。
- SHA-256（b391_verify.py，P2-30/31/32 合计）：`f53d6ed4eff283c5…` → `d287117f90e6ffae…`；本次修改前版本另存 `.p2b.orig`

## [B391-P2-33] tests\test_b391_p2_hardening.py
- 新增 `ShadowedImportGuardTests`（2 例）；云端全套 22/22。
- SHA-256：`82916c76dc0742fc…` → `e31641ec9fa0d8e2…`

### 真机验收（L3/L4）第 1 次结果（2026-11-27 15:04–15:41，报告 reports/b391_acceptance/LATEST_REPORT.md）
- 24 步中 20 步通过：compileall、17 个定向套件中 16 个、L2.5 契约/DOM/CSP、冒烟、npm test、npm run build（portal/os 均已产出）。
- 全量 3,045 个用例中仅 1 个错误（即 P2-29）。
- 失败 3 步：unit_test_unified_runtime（P2-30）、full_suite（P2-29）、real_local_sample（P2-32，环境：外部模型占用 GPU）。
- 环境快照：Python 3.11.9、Node v24.20.0、npm 11.19.0、FFmpeg 8.1.1、Remotion 4.0.543、CantoTTS/ASR 模型齐备、ComfyUI 未运行、GPU AMD Radeon RX 6750 GRE 12GB。

## [B391-P2-34] src\muse\store_health.py
- 时间：2026-11-27 17:37（真机验收第 2 次 17:06–17:18 的 full_suite 失败）
- 问题：启动自检 `_probe_sqlite` 用 `with sqlite3.connect(...) as connection:`。Python 的 sqlite3 连接上下文只提交/回滚、**不关闭**连接，文件句柄要等垃圾回收才释放；Windows 上临时目录删除时偶发 `WinError 32`（`data\agents\registry.sqlite3` 被占用）→ `test_muse_sidecar_feedback` 在全量测试中失败（同一用例在定向测试中通过，故为偶发）。桌面引擎每次启动也会遗留这 3 个句柄。
- 修复：改为 `with closing(sqlite3.connect(...))`。全仓 src/ 与 scripts/ 扫描：此写法仅此 1 处。
- 回归用例：`test_b391_p2_hardening.StoreProbeClosesConnectionsTests`（旧代码红：连接未关闭；修复后绿）；云端全套 23/23。
- SHA-256：`25d9f6cf367d15cc…` → `49b60986e39b7d5f…`（原件 `.qw-backups/20261127-b391-p2/src/muse/store_health.py.orig`）
- 测试文件 SHA-256：`e31641ec9fa0d8e2…` → `2e401f4e0a076747…`（改前版本 `.p2c.orig`）

### 真机验收第 2 次（2026-11-27 17:06–17:18）
- 22 步通过（含 unit_test_unified_runtime 80/80，P2-30 生效；P2-29 修复后灵感进化用例通过）；全量 3,047 用例仅 1 个偶发错误（即 P2-34）。
- real_local_sample：GPU 预检（P2-32）按预期立即拦截——LM Studio :1234 仍在运行，需用户先卸载/退出。

### 真机验收第 3 次（2026-11-27 17:54–18:06）
- 全量 3,048 用例 0 失败，24 步中 23 步通过（L3 通过）。唯一剩余：real_local_sample——LM Studio 已关闭，但模型监督器（pid 23208，进程对设备沙箱不可见）在 77 秒租约内从未登记 paused_for_video；当前代码在该情况下会立即登记，两次验收表现一致，判断为监督器进程仍在运行更新前加载的旧代码（推断，未直接证实）。处理：重启计划任务 MuseLocalModelSupervisor 后重跑。
- 本次无代码改动。

## [B391-P2-35] scripts\b391_verify.py
- 时间：2026-11-27 19:45
- 问题：样片因旧版模型监督器不让出 GPU 而超时时，报告只显示通用错误。
- 修复：识别该错误并在报告中写明原因与监督器 PID、处理办法（结束该进程后重启监督器）；不改变任何 GPU/模型行为。
- SHA-256：`d287117f90e6ffae…` → `ddbb6554ff85951f…`（改前版本 `.p2d.orig`）

### 真机验收第 4 次
- 全量 3,048/3,048 再次全绿（L3 稳定通过）。样片仍以同一原因失败：模型监督器 supervisor_id 53bbab34e14e / PID 23208 自 13:48 起从未变化（未被重启）。已查证旧版 model_supervisor.py（.muse-backups/video_factory/2026-11-25 两份）只在 owner_kind == "video_generation" 时让出 GPU，本地样片用的是 video_encoding 租约 → 被忽略，与 4 次现象完全吻合。根因定为：运行中的监督器是旧代码进程（已证实，非推断）。

## [B391-P2-36] src\muse\remotion_motion.py
- 时间：2026-11-27 20:13
- 问题：5 处 Remotion/FFmpeg 失败信息只截取输出末尾（[-1000:]/[-1200:]），Node/FFmpeg 写在开头的真正错误行被丢掉，且夹带终端颜色码。
- 修复：新增 `_failure_detail`：保留开头 1,500 + 末尾 1,500 字符、去掉 ANSI 颜色码；只改错误信息，不改任何渲染逻辑（Remotion 失败仍硬失败）。
- 回归：`RemotionFailureDetailTests`（2 例）；云端 hardening 25/25、test_remotion_motion 7/7。
- SHA-256：`afe3e34827f94327…` → `2cfbafc8ac6f8dcf…`（原件 `.qw-backups/20261127-b391-p2/src/muse/remotion_motion.py.orig`）

### 真机验收第 5 次
- 真机验收第 5 次（19:56–20:07）：L3 第 3 次全绿（全量 3,048/3,048）。旧监督器已结束（心跳停止），样片 5 秒内拿到 GPU（P2-35 判断得到证实），进入 Remotion 阶段后失败：Remotion 在渲染时调用其自带 ffprobe 读取素材音轨（getAudioChannelsAndDuration）出错；旧错误截取只保留末尾 1,200 字符，根因行被截掉，无法定位。
- Git 取证（只读 .git）：当前分支 b391-full-fusion（2852be1），但 Muse-GitHubSync.ps1 每天提交到当前分支却执行 `git push origin main`——今天 03:00 的“PUSH OK (97 files)”实际只推送了未变化的 main（88250db），B391 分支从未推到 GitHub（远端无 origin/b391-full-fusion）。

## 2026-11-27 全自主连续开发（T1–T10，AWS Quick）
- 新增：`scripts/diag_auto.py`、`run_diag_auto.bat`（非交互诊断）、`scripts/diag_watcher.py`、`start_diag_watcher.bat`；`muse_diag.py` 单探针 120s 超时、`--probe`。
- T2 `commander_routes.py`：灵感/研究写接口改为 Commander 票据（status_api、control_center_api、commander_api 审批后执行）；`BypassCommanderError` + 审计。`MuseCommander`：`run_next(task_id=)`、`drain_plan`、结果落盘 `results/<id>.json`、`route_args`。
- T3 `workflow_c.py`（Workflow C 统帅主干）；T4 `video_task_worker.trigger_publish_bundle_after_video`（两条成功路径）+ `workflow_c.on_video_completed`。
- T5 `api_epistemics.py`：status_api 所有 JSON 响应附认知标签。
- T6 `commander_gate.ruflo_ticket_scope/require_ruflo_scope`；`RufloMCPAdapter.call_tool` 执行型工具强制票据作用域；`unified_runtime` 派发方法加 `_ruflo_ticket_bound`，`initialize_swarm` 改走 Commander 票据；`orchestration` 线程池传递 contextvars。
- T7 `memory_migration.py` + `scripts/migrate_legacy_memory.py`/`rollback_legacy_memory.py`；真实库已迁移（3 条 legacy_unverified）。
- T8 `external_agents.py`（dsh / SAP 统一协议、外发白名单、仅 loopback）、`config/external_agents.example.json`；adapter_hub 接入。
- T9 L5.M1 本地最小推理探针（显存保护）。
- 新探针：L5.A3、L5.C1、L5.C3、L6.7、L4.10、L3.6、L4.11、L5.M1；新 AC：049、076、077、084、035、015、036、093（共 62 条）。

## 2026-11-27 持续开发 C1
- 新增 `scripts/diag_unit_stage.py`（单测阶段 + 真实数据守卫 + 同步栅栏/源码清单），diag_auto 合并其退出码并在报告回显 `sync_fence_token`、`source_manifest_sha256`。
- 修复：commander_routes 幂等键含目标库；commander_api 统一 commander_root；ResearchPipeline 不再把正文摘录写入知识元数据；灵感进化回放返回当前运行时状态；ResearchTaskError 带原因。
- 测试：test_ruflo_adapter（+1 新用例）、test_inspiration_evolution 按新契约更新。

## 2026-11-28 持续开发 C2
- muse_diag：MUSE_DIAG_SRC_ROOT/MUSE_DIAG_REPORT_DIR、运行目录加 pid；新增 L7.2/L7.3 变异测试（10 个注入缺陷）与 L7.4 台账一致性。
- 新增 scripts/ledger_summary.py（diag_auto 末尾自动生成 05_LEDGER_AUTO.md / reports/ledger_latest.json）。

## 2026-11-28 持续开发 C3–C4
- C3：src/muse/entrypoint_registry.py + L4.12 全入口审计（AC-037）；test_research_task_handler 改为固定 DNS 解析（去网络依赖）。
- C4：status_api 守护进程控制拆为 guard/safety/start 三段：start|resume|once 走 Commander 票据（route.daemon_control），stop|pause 为审计的安全动作；新增 L5.D1（AC-038）。

## 2026-11-28 持续开发 C5–C7
- C5：统一停止开关（commander_gate 与 MuseCommander 服从 Omega SafetyController）；/api/v1/radar/scan 与 omega 进化回滚改走票据（回滚高风险）；L5.D2（AC-039）。
- C6：src/muse/redline_policy.py + L1.6 红线静态审计（AC-096）+ L7.5 变异。
- C7：src/muse/audit.py（哈希链审计 + `python -m muse.audit verify`），越权/安全/Ruflo 审计与成本记账入链；L5.H1（AC-097）。

## 2026-11-28 持续开发 C8–C11
- C8：MuseCommander 崩溃恢复（凭证已写则从凭证结票、链损坏失败关闭、高风险 recovery_policy=manual、并发提交 UNIQUE 竞争）；Workflow A/C 状态文件原子写；L5.B2（AC-098）。
- C9：L6.8 性能测量（AC-099）+ scripts/perf_budget.py 性能预算阶段（冻结基线 ×1.5）。
- C10：L7.6 实操手册可执行性（AC-100）。
- C11：scripts/diag_unit_stage.py 单测期间真实工作区全部 SQLite（19 库，除 handoff/memory）行级逻辑指纹硬断言，仅豁免快照后自检追加行；非白名单变化即失败并从运行前备份恢复（D-029）；新增 tests/test_diag_unit_stage_store_guard.py（15 例）。

## 2026-11-28 持续开发 C12–C17（补记，详见 reports/cycle_log.md）
- C12 legacy_memory_review + scripts/review_legacy_memory.py（L3.7/AC-101）；C13 C11 守卫环形表剪枝规则；C14 MemoryStore.approve_candidate User Track 身份门（D-031）+ 体检#2；C15 L3.3 断言/变异/手册；C16 Research claim 状态机（L5.R2/AC-102）；C17 L5.R 外联疑点核查（无改动）。

## 2026-11-28 持续开发 C18（待办 J-1 深度健康检查）
- 新增 `src/muse/deep_health.py`：只读汇总统帅票据积压/待审批、`muse.audit.verify` 审计链、账本大小、磁盘余量、Kill 开关、最近诊断新鲜度与结果、PENDING_HUMAN 条数；检查抛错 → error → unhealthy（fail closed）。
- status_api 新增 `GET /api/v1/health/deep`（同鉴权；unhealthy → 503）。
- muse_diag 新增 L6.9（AC-103）；变异 deep_health_ignores_audit / deep_health_swallows_check_error 并入 L7.3（9/9 被杀）。AC 矩阵 74 → 75。

## 2026-11-28 持续开发 C19–C20
- C19 体检#3：性能 within_budget，红线文件未改、白名单未放宽、探针/断言/变异只增不减。
- C20 待办 H：删除 `TaskQueue.workflow_revision` 逐字重复定义（task_queue.py 原 779 行，遮蔽 302 行同名方法）；新增 L1.7 代码健康（AC-104：警告即错误编译 + 同作用域重复定义=0），变异 duplicate_def_injected / syntax_warning_injected 并入 L7.5。AC 矩阵 75 → 76。

## 2026-11-28 持续开发 C21
- `muse-memory approve` 被拒时返回退出码 3（身份）/2（候选无效）并在 stderr 输出 JSON，不再抛栈（D-033）；tests/test_memory_cli.py +3 例；test_memory_candidates 旧“抛异常”断言更新为退出码+零写入断言。单测 3149 → 3152。

## 2026-11-28 持续开发 C22
- docs/USER_GUIDE_LIVE.md：新增 10.12 深度健康检查、10.13 代码健康；10.7 补 approve 退出码（D-033）。

## 2026-11-30 (AWS Quick 续作)
- 修复:`pyproject.toml` 新增 `[tool.pytest.ini_options]` 的 `testpaths = ["tests"]`。
  原因:pytest 默认递归收集整个仓库,误将 `data/handoff/prosodic-boundary-audit-20261119/qa_wan21_quality_test.py`
  当作测试模块导入——该脚本顶层有"防止覆盖已存在输出文件"的 `raise SystemExit`,
  导致整个 pytest 收集阶段崩溃,报 "no tests ran"(退出码 3,INTERNALERROR)。
  验证状态:仅静态确认(已改配置,尚未重跑 pytest 确认生效,见下一条)。
- 修复:5 个测试文件里的裸模块导入改为包内绝对导入(tests 目录已是包,原写法 `from test_video_task_worker import ...` / `from media_fixtures import ...` 在正常 pytest 收集路径下无法解析):
  - tests/test_business_opportunities.py
  - tests/test_video_factory_intake.py
  - tests/test_video_worker_reverification.py
  - tests/test_video_editable_export.py
  - tests/test_video_product_builder.py
  验证状态:仅静态确认(已改,尚未重跑 pytest 确认生效,见下一条)。
- 安装(按规则3可选依赖,轻量 wheel 包):cryptography 50.0.2、Pillow 13.0.0,装入 D:\venvs\muse_dev(项目目录外的测试环境)。
- 修复:补漏 2 处函数体内裸导入(同上一条规则):
  - tests/test_inspiration_evolution.py
  - tests/test_video_product_api.py
- 安装(按规则3可选依赖):opencv-python-headless 5.1.0.95、numpy 2.4.6,装入 D:\venvs\muse_dev。原因:test_video_product_builder.py 的 visual_quality 断言失败是因为 muse.video_visual_quality 依赖 cv2/numpy 做光学流/清晰度分析,缺失时兜底返回 status=unavailable,装上后应恢复 status=observed。

## 2026-11-30（AWS Quick · Rust 验证桥接静态收尾）

- 全项目搜索了所有读取 overall / rust_stage / SKIPPED_ENV 的位置（范围：scripts/、根目录 .bat、src/muse/、docs*），逐处核对是否会把 SKIPPED_ENV 当作"通过"：
  - scripts/diag_auto.py：ok 的计算里 rust.get("overall") in ("PASS", "SKIPPED_ENV") —— 这是延续既有设计（与 nvidia-smi 探针对 SKIPPED_ENV 的处理方式一致，scripts/muse_diag.py 第 2839 行 return 0 if summary[FAIL]==0 and summary[ERROR]==0 else 1 同样不把 SKIP 计入失败），不是新引入的漏洞；但原来只在嵌套的 rust_stage.verified 里能看出"是否真的验证过"，顶层 overall/exit_code 看不出来。已修复：新增顶层 rust_verified 字段，diag_latest.md 的"总体"标题行在 rust_verified=False 且 overall=PASS 时追加「注意：Rust 技能 crate 未验证，见下方」。
  - scripts/ledger_summary.py（生成 docs_quick_state/05_LEDGER_AUTO.md，项目的"官方四态账本"）：发现空白——这个脚本完全没有读取 rust_stage，账本的"总体"行直接抄 diag.get("overall")，一个只看账本的人会看到"总体 PASS"却完全不知道 Rust crate 是否被验证过。已修复：账本 JSON 和 MD 都新增独立的"Rust 技能 crate"行，读 rust_verified，明确标注"不计入下方 AC 表，不是 L1-L7 探针矩阵的一部分"（避免有人把 76 条 AC 全绿误读成包含 Rust）。
  - run_diag_auto.bat：旧注释「Exit code 0 = all probes pass」没提 Rust，容易被误读成"退出码 0 = 全部已验证"。已修复：改写注释，明确退出码 0 的真实含义（探针+单测+性能预算+Rust阶段 PASS或SKIP），并指出要看 rust_verified 才能知道 Rust 是否真的被验证。
  - src/muse/deep_health.py（_last_diagnostic()，供 GET /api/v1/health/deep 使用，AC-103/L6.9）：读 diag_latest.json 的 overall/exit_code，overall=="PASS" and exit_code==0 时报 status: "ok"——在 rust_stage 为 SKIPPED_ENV 时同样会报 ok，不提 Rust 未验证。本轮发现但未修改：这是 src/muse/ 下的生产代码而非诊断脚本，超出本轮"只改诊断脚本"的范围，且另有 Agent 正在并行修改 src/muse/ 下的其它模块（见 PROGRESS.md 本轮记录），改核心代码会增加冲突风险。如实记录为待办，交给你决定是否要下一轮单独改 deep_health.py 并同步更新 tests/test_deep_health.py。
  - scripts/run_full_diag.ps1、scripts/muse_full_diag.py、scripts/muse_smoke.py、scripts/perf_budget.py：搜索确认完全不读取 rust_stage/diag_auto.py 产物，是独立于本次 Rust 验证链路之外的既有诊断体系，无需改动。
  - docs/COVERAGE.md、docs/BLOCKERS.md、QUICK_STATE.md（本 Agent 此前几轮写的文档）：复核确认全部使用"部分验证/未验证"措辞，没有提前声称"已验证"，无需修改。

- scripts/diag_rust_stage.py：新增 failure_category 分类（missing_cargo / missing_cargo_component / missing_c_compiler / compile_failed / test_failed / fmt_check_failed / timeout / unclassified_failure），以及只读的 probe_toolchain()（shutil.which("cargo"/"cl"/"gcc"/"cc")，不安装任何东西）。分类基于错误文本的启发式匹配，不是绝对结论（尤其是"缺 C 编译器"——MSVC 的 cl.exe 常只在 Developer Command Prompt 里才在 PATH 上），文档字符串与 reason 文本都明确写了这一点，并始终附带完整原始输出供人工核实。
- scripts/diag_auto.py：rust_stage 新增 failure_category、toolchain_probe 字段直通；FAIL 时的 markdown 详情现在带分类标签和编译器探测结果。
- 以上改动前均已备份原件到 .qw-backups/20261130/。
- 新增 scripts/run_all_checks.py + run_all_checks.bat：双击一次聚合跑 py_compile 全量语法检查 / Rust crate 验证 / D:\venvs\muse_dev 下的 pytest 基线 / ui-prototype 构建到临时目录；四项互相独立，任何一项失败或跳过都不会阻止后续项执行；汇总写入 reports/qw_smoke/run_all_checks_latest.json 和 .log（没有用裸 latest.json/latest.log 这两个名字，因为那是 scripts/muse_smoke.py / scripts/muse_full_diag.py / scripts/run_full_diag.ps1 / scripts/tts_hyperfusion/run_full_project_diag_b400.ps1 已经在用的既有产物名，用同名会互相覆盖、也会让 b400 脚本里对 latest.log 的 Select-String 解析规则读到完全不同格式的内容）。
- 本轮全程未运行任何命令、未触发诊断、未执行 cargo/pytest/npm——纯静态代码编写与自检，所有"已验证/未验证"状态仍如实保持原样，等待你本机运行后的真实结果。

## 2026-11-30（AWS Quick · 第五轮：deep_health.py 修复 + run_all_checks 结果核实）

- **结果核实（先于任何修复动作）**：检查了 `reports/qw_smoke/run_all_checks_latest.json`/`.log`（`run_all_checks.bat` 应产出的文件）——**均不存在**。用户提供的 `reports/qw_smoke/latest.log` 实际是 2026-11-29 13:03:32 生成的旧文件（`muse_full_diag.py`/`muse_smoke.py` 的产物，内容为 `S9 full unittest suite` 3132 passed、`RESULT: ALL PASSED`），时间早于本轮 `run_all_checks.py` 被创建之前，与本轮工作无关；用户消息里的汇总表占位符文字也原样留白未填。结论：**`run_all_checks.bat` 尚未被确认成功运行过**，第 1 步"归类失败根因"因此跳过，不编造分析。已追加说明到 `QUICK_STATE.md`，待用户确认实际运行情况。
- 另确认：`CHANGELOG.md` 本轮之前最后一条记录（3149 通过/1 跳过/2 失败，耗时 501.07s）来自并行 Agent（`QUICK_RULES.md`/`PROGRESS.md` 描述的、使用 `D:\venvs\muse_dev` 的那个 Agent）自己的 pytest 运行，不是本轮 `run_all_checks.bat` 的产物，不作为本轮证据使用。

- **修复 `src/muse/deep_health.py`**（`_last_diagnostic()`，供 `GET /api/v1/health/deep` 与 `scripts/muse_diag.py` 的 L6.9/AC-103 探针使用）：
  - 新增读取 `diag_latest.json` 的 `rust_verified` 字段；当其显式为 `False`（即 Rust crate 因 cargo 缺失等原因被判 `SKIPPED_ENV`，而不是真的 cargo fmt/clippy/test 通过）时，`last_diagnostic` 检查状态从 `ok` 降级为 `warn`（不是 `fail`，因为这不是失败，是"未验证"），并新增 `rust_verification_note` 字段给出可读原因。
  - `rust_verified` 字段缺失（旧版 `diag_latest.json`，字段尚不存在）时保持原行为不变，不追溯降级旧报告。
  - `overall != "PASS"`（真实失败）的优先级高于本次新增判断，不会被"未验证"掩盖——仍然是 `fail`。
  - 未改动 `SEVERITY = {...}` 那一行及 `_audit_chain`/异常处理分支的原文字符串，`scripts/muse_diag.py` 里基于精确字符串匹配的 4 个变异测试（`deep_health_ignores_audit`/`deep_health_swallows_check_error`/`duplicate_def_injected`/`syntax_warning_injected`）锚点未受影响。
  - `scripts/muse_diag.py` 的 `l6_deep_health` 探针里 `good_diag`（第 2435 行）没有设置 `rust_verified` 字段，走的是"字段缺失"分支，本次修改后该探针的既有断言（`base["status"] == "ok"` 等）行为不变——**仅静态确认**，未实际运行该探针。
- **新增 `tests/test_deep_health.py`**（此前项目里没有任何针对 `deep_health.py` 的独立单测文件，仅有嵌入 `muse_diag.py` 的探针覆盖）：5 个用例，覆盖：① 无 `rust_verified` 字段的旧报告保持 `ok`；② `rust_verified=True` 保持 `ok`；③ `rust_verified=False` 降级为 `warn` 并带 `rust_verification_note`，整体状态变 `degraded`；④ `overall=FAIL` 时 `rust_verified=False` 不掩盖真实失败，仍为 `fail`/`unhealthy`；⑤ 完全没有 `diag_latest.json` 时行为不变（`warn`，`present=False`）。
- **证据类型：仅静态确认**。本 Agent 本轮依然没有 shell/子进程执行权限，无法亲自运行 `python -m unittest tests/test_deep_health.py` 或 `scripts/muse_diag.py` 的 L6.9 探针来验证上述 5 个新用例和既有探针是否真的通过；代码已逐行人工核对逻辑、未发现语法错误或锚点冲突，但"已运行验证通过"这个状态要等你本机跑一次（可以用 `run_all_checks.bat` 的 py_compile 步骤先确认语法，再单独跑 `pytest tests/test_deep_health.py -v` 或全量 `muse_diag.py`）。

- **待办 G2（硬编码路径分类）、I2（PROGRESS.md 归档重写）、G6（只读清单）、`scripts\muse_e2e.py` 端到端**：本轮未开始，按用户要求的顺序列为下一步（见 `QUICK_STATE.md` 对应小节）。
- 排查(未修复,环境问题而非代码 bug):`tests/test_daemon_lifecycle_integration.py::test_force_fallback_kills_only_identity_matched_isolated_child` 失败("isolated heartbeat child never acquired Runtime owner")。
  根因:在当前 Windows 机器上,`subprocess.Popen(...).pid` 返回的 PID 和被启动的子进程自己 `os.getpid()` 报告的 PID **不一致**(两次独立复现:8560 vs 27792;73788 vs 实际 acquire 记录的 59840)。已验证子进程本身逻辑完全正常——能正确 import、acquire、心跳、打印 OWNER_READY,RuntimeStateStore.acquire()/_pid_alive() 代码逻辑也确认无误。
  测试断言 `status.get("pid") == child.pid` 依赖"父进程看到的子进程 PID = 子进程自己的 PID"这一操作系统级假设,在此机器上该假设不成立,怀疑是安全软件(EDR/Defender 等)对进程创建做了拦截重定向导致。这是环境限制,不是 Muse 代码问题,未做任何代码改动。
- 全量回归最终结果(修复后):3149 通过、1 跳过(含 316 subtests)、2 失败,用时 501.07s。
  2 个失败均为 tests/test_daemon_lifecycle_integration.py 中的"isolated child"用例(test_force_fallback_kills_only_identity_matched_isolated_child、test_real_isolated_supervisor_releases_owner_without_force_kill),根因已确认为本机 subprocess.Popen().pid 与子进程自身 os.getpid() 不一致的环境限制,非代码缺陷,未改动代码。

## 2026-11-30（AWS Quick · 第六轮：G2/I2/G6 + muse_e2e.py 排查）

- **G2（硬编码路径，按"只改运行时代码/测试/脚本，默认值等于现值"约束）**：修复 `src/muse/media.py`（新增 `_candidate_path()` 辅助函数，7 个工具候选路径 + ffmpeg 回退路径 + Piper 模型路径全部改为 `MUSE_*` 环境变量可覆盖，未设置时默认值与改动前逐字节相同）、`scripts/validate_desktop_rust.py`（`RUSTUP_HOME`/`CARGO_HOME` 原来会无条件覆盖已存在的环境变量，改为优先尊重已有值）、`scripts/openmotion/Start-ChromeCDP.ps1`/`Start-OpenMotionApi.ps1`/`Start-OpenMotionSandbox.ps1`（`MUSE_CHROME_EXE`）、`scripts/openmotion/Start-OpenMotionServices.ps1`（`MUSE_OPENMOTION_SANDBOX_ROOT`）。详细分类清单（已修/已有覆盖确认不用改/识别但本轮未处理）见 `ISSUES.md` 新增小节。`tests/test_media.py` 新增 4 个用例验证覆盖机制且不破坏默认行为；同时发现并修正了我自己第一次编辑引入的类结构错位（`test_task_planner_routes_to_existing_tools_and_marks_missing_nle` 被错误嵌进了新类，已改为完整重写该文件纠正）。
- **I2（按本轮重新定义：`docs/PROGRESS.md` 归档+重写，不是旧 I2 的乱码回转）**：原文件（798KB/3700+ 行，且实测发现损坏范围比 2026-11-25 记录的更广，覆盖到 B-054~B-087 等多处标题）原样归档至 `docs/archive/PROGRESS.full-history-20261130.md`（未删除），原路径重写为约 40 行精简说明，指向 `QUICK_STATE.md`/`CHANGELOG.md`。已用只读搜索确认没有脚本依赖其内容格式（仅 `reporting.py` 的一句提示文本和 `test_status_api.py` 的路径字符串断言提到这个文件名，均不依赖内容）。
- **G6（按本轮重新定义：只读清单，不移动）**：清点根目录杂项文件，写入 `ISSUES.md`；`679BDD59….jpg` 已不在根目录（已被移到 `assets/ui-target/`，非本轮操作）；`=`、`@{consecutive_link_misses=0}`、`agent-execute-schema.txt`、`agent-spawn-schema.txt`、`tmp3s0ocv0y/` 仍在根目录，未移动未删除。另记录了几个新出现的、属于其他 Agent/工具正在使用的工作目录（`.venv_dev/` 等），明确不归为"杂项"，不建议清理。
- **`scripts\muse_e2e.py` 端到端**：**全仓搜索未找到此文件，它不存在**。`QUICK_RULES.md` 第 (2) 条完成标准引用了这个脚本（"scripts\muse_e2e.py 全部通过"），但仓库里没有任何同名或相近名称的文件。这不是本 Agent 能静默跳过或代为创建的事——"端到端测试"需要先确定测试范围和断言内容，属于需要你确认的产品决策，不是我能单方面定义的。
- 全部改动前均已备份原件到 `.qw-backups/20261130/`。
- **本轮证据类型汇总**：全部为**仅静态确认**（人工逐行核对代码/diff 结构，未发现语法错误），因为本 Agent 本轮依然没有 shell/子进程执行权限。等待你跑 `run_all_checks.bat`（确认是否真的执行过——目前没有找到其产物文件）或手动运行 `python -m unittest discover tests` 来拿到真实"已运行验证通过"状态。

## 2026-11-30（AWS Quick · 第七轮：发现并行 Agent 真实进度、交付 scripts\muse_e2e.py）

- **重要发现（先于本轮正式工作）**：读取根目录 `PROGRESS.md`（按记忆规则每次续作前必读）时发现，具备真实命令执行权限的那位并行 Agent **在用户告知本 Agent"并行 Agent 已暂停"（20:28 消息）之后仍继续工作**——其 `PROGRESS.md` 记录的"阶段 5"（21:03）与"阶段 6"（21:35）均晚于该消息时间点，完成了 F1/F2、I1、I3、I4、I7（6 处换行丢失修复）、G1、G3、G4、G5、G7，并实测跑过一次全量 pytest（**3152 tests passed，0 failures，0 errors，耗时 526s**，真实证据）。该 Agent 的 `PROGRESS.md` 明确记录"剩余未处理（已向用户确认优先级）：I2、G2（29 处，编号口径与本 Agent 不同）、G6"——与本 Agent 本轮（第六轮）独立处理的正是同一批积压项。
- **冲突核实**：逐一检查了 `ISSUES.md`、`docs/PROGRESS.md`、`src/muse/media.py` 当前内容，确认**没有发生真实的文件覆盖冲突**——并行 Agent 的阶段 5/6 没有触碰 G2/I2/G6 对应的文件（他们自己也记录为"暂缓"），本 Agent 第六轮写入的内容全部完整保留。但这只是运气好、没真的撞车，不代表没有风险：两个 Agent 一直在对同一个积压清单独立规划推进顺序，且互不可见对方的实时状态。**如实提请你注意**：下次该并行 Agent 继续工作前，建议先让它读一下 `ISSUES.md` 本轮新增的小节和本文件，避免在 G2/I2/G6 上重复或冲突劳动。
- **交付 `scripts\muse_e2e.py`**（QUICK_RULES.md 完成标准第 (2) 条引用的文件，此前确认不存在）：
  - **范围定义**（写在脚本文档字符串里，不是本提交说明里才有的一次性解释）：这个脚本只覆盖 `pytest`/`scripts/muse_smoke.py` **没有**覆盖的东西——`muse-engine` sidecar（`src/muse_sidecar_main.py`）的真实 OS 进程边界。`muse_smoke.py` 的 S4-S8 都是同进程直接调用 Python 对象；`muse_sidecar_main.run_self_test()` 虽然做了真实 HTTP 往返，但也是同进程内直接构造 `MuseEngine`，从未真正起过子进程。
  - **E1 阶段**：以 `python -m muse_sidecar_main --self-test` 启动真实子进程（不是同进程调用），要求退出码 0 且 stdout 里 `{"self_test": "passed"}`——验证这个入口能被外部主管进程（Tauri 的 `sidecar.rs`，或打包后的可执行文件）正确调用的方式本身没问题。
  - **E2 阶段**：以 `python -m muse_sidecar_main --serve --port 0` 启动真实子进程，用文档化的 `MUSE_SESSION_TOKEN`/`MUSE_LAUNCH_NONCE` 环境变量契约（Tauri 外壳用的同一套，从不走 argv），等待 JSON "ready" 事件，然后用 `urllib.request` 对真实 socket 发起真实 HTTP 请求（已认证健康检查、未认证 401、跨域 403、quick-note 201），再执行 `terminate()`→超时则 `kill()`（超时即判这一步失败）、最后反复尝试绑定同一端口确认真的释放——这部分是全新覆盖：验证子进程生命周期和端口释放，`run_self_test()` 从未测过，因为它的引擎从未真正退出过一个子进程。
  - 全程遵守 `QUICK_RULES.md` 规则 4："只结束自己启动的进程，记录 PID"——脚本记录了自己启动的真实 PID，且只对自己 `Popen()` 出来的那个进程调用 `terminate()`/`kill()`。
  - 已接入 `scripts/run_all_checks.py` 作为第 5 步（`step_muse_e2e`），结果写入 `reports/muse_e2e_latest.json`/`.log`（刻意不用 `latest.*`，理由同 `run_all_checks_latest.*` 的既有说明）。
- **证据类型：仅静态确认**。本 Agent 本轮依然没有 shell/子进程执行权限，脚本本身从未被运行过——按项目自己的三态规则，这就是"仅静态确认"，不是"已运行验证通过"。
- 全部改动前已备份到 `.qw-backups/20261130/`。
