# B399 — OpenMotion Studio 渲染回流与来源契约审计

日期：2026-11-29  
范围：Muse ↔ OpenMotion main commit `05a28737dc8e12da3909219b81eda812c99a112e`；HyperFrames v0.9.7 对照 commit `8c799ebd1b673dc2a61a06b0ba4e283c1b42b2f4`。

## 本批次完成状态

| 事项 | 状态 | 已交付内容 | 验收边界 |
|---|---|---|---|
| OpenMotion / HyperFrames 来源四栏报告 | 已验证 | `reports/OPENMOTION_SOURCE_RECON_B399.md`，含固定 commit 文件路径、行号、blob SHA、未知字段与 fail-closed 决策 | 基于固定源码，不等同真实 Studio 导入 |
| `hyperframes.json` 契约 | 已验证 | 必填 registry + paths；paths 必须含 blocks/components/assets；可选 media.autoProxy；不允许任意字段 | 与 pinned v0.9.7 schema 对照；本地工程导入仍待验收 |
| Motion.md 字段 | 已验证 | 明确其是创作说明文档，Muse 表格是本地约定，不是上游 parser schema | 不依赖 Studio 解析 Motion.md |
| 转场标注 | 已验证 | 仅输出上游能读取的 `data-transition-label` 标签；Muse overlap seconds 留在 manifest/Motion.md；未知 data-muse-transition-in/out 不输出 | 标签不是视觉效果；transition_visuals_applied 保持 false |
| 多镜头工程恢复 | 已验证 | 从产品包恢复逐镜头源视频与 Remotion 重叠区间，完整性校验与缺源 fail-closed | 已有相关单元测试；Studio 时间轴显示仍待手工验收 |
| Studio MP4 QA 回流 | 已验证 | `src/muse/openmotion_render_qa.py` 调用既有 `inspect_video_file()`，绑定源产品、工程树、渲染 MP4 哈希，并把技术警告映射回镜头 | 使用本机 FFmpeg 生成真实小 MP4 做集成验证；不是 OpenMotion Studio 导出的实片 |
| PowerShell 安装与启动脚本 | 已实现待验收 | 固定 OpenMotion commit + package-lock Git blob；只用 `npm ci`；Node engines 检查；Vite 只绑定 127.0.0.1 | 用户在本机手动执行；本助手不运行依赖安装 |
| Studio 导入/播放/渲染验收 | 已实现待验收 | `docs/OPENMOTION_STUDIO_IMPORT_CHECKLIST.md` 明确每步操作与预期现象 | Studio GUI 未在本轮运行；没有 Studio 导出 MP4 |
| 参考视频语义拆解 | 规划中 | 先区分 Muse 当前 saliency/composition/motion heuristics 与真正语义镜头识别 | 没有可靠的自动语义拆镜来源，不编造检测结论 |

## QA 回流接口

命令入口：

```powershell
py -3.11 -m muse.openmotion_render_qa --rendered-mp4 "D:\path\studio-render.mp4" --project-manifest "D:\path\openmotion-project\muse-openmotion-manifest.json" --output-report "<MUSE_ROOT>\reports\openmotion-qa\B399_RENDER_QA.json"
```

报告绑定：
- 源产品 initiative_id / version_id / source manifest SHA-256 / source MP4 SHA-256；
- OpenMotion manifest SHA-256；
- 工程文件树版本 SHA-256、文件数、总字节数及逐文件 SHA-256；
- Studio 输出 MP4 大小与 SHA-256（QA 前后复核）；
- FFprobe 检查、FFmpeg 完整解码、技术 warning → shot mapping。

默认边界：渲染 MP4 ≤ 500,000,000 bytes；工程 ≤ 500,000,000 bytes / 5,000 files。工程或渲染在检查期间发生变化、来源 hash 不符、解码失败、超限、镜头表不可信，均 fail-closed。技术通过后 `render_verified=true`；`publication_approved=false` 永不由此报告开启。报告必须放在导入工程目录之外。

## 上游固定版本审计结论

- OpenMotion 源码 pin：`05a28737dc8e12da3909219b81eda812c99a112e`。
- 最新 raw tag：`v0.6.8-test.21`（test tag）；最新非 test semver tag：`v0.2.1`。官方 GitHub Releases 页没有发布的 Release 条目。
- LICENSE：Apache License 2.0。
- package.json `engines.node >=22.18.0`，用户本机 Node 24.20.0 满足最低版本；同一提交 README 使用 Node 26.11.1 作为本地运行基线，因此 engines 满足不等于 Node24 的真实运行已经通过。
- HyperFrames v0.9.7 schema URL：`https://hyperframes.heygen.com/schema/hyperframes.json`。
- `data-transition-label` 是 Studio timeline label；它不会自己创建转场动画。Muse 自定义 `data-muse-transition-in/out` 语义 unknown，故不输出。

详见 `reports/OPENMOTION_SOURCE_RECON_B399.md`。

## 文件与验证

本批次文件：
- `src/muse/openmotion_render_qa.py`
- `tests/test_openmotion_render_qa.py`
- `src/muse/openmotion_adapter.py`
- `tests/test_openmotion_adapter.py`
- `scripts/openmotion/Install-OpenMotionStudio.ps1`
- `docs/OPENMOTION_STUDIO_IMPORT_CHECKLIST.md`
- `docs/MUSE_OPENMOTION_FUSION.md`
- `reports/OPENMOTION_SOURCE_RECON_B399.md`
- `docs/PROGRESS_B399_OPENMOTION_STUDIO_RENDER_QA.md`
- `CHANGELOG.md`
- `QUICK_STATE.md`
- `MUSE_PROJECT_MAP.md`

### 实际验证输出（2026-11-29）

| 命令/测试 | 实际结果 |
|---|---|
| `py -3.11 -m compileall -q src/muse/openmotion_adapter.py src/muse/video_editable_export.py src/muse/openmotion_render_qa.py tests/test_openmotion_adapter.py tests/test_video_editable_export.py tests/test_openmotion_render_qa.py` | 退出码 0；无编译错误 |
| `test_openmotion_render_qa.py` | Ran 8 tests — OK；其中 `test_real_ffmpeg_generated_mp4_is_probed_and_fully_decoded` 用 FFmpeg 真正生成 MP4 并执行 FFprobe + 完整解码 |
| `test_openmotion_adapter.py` | Ran 4 tests — OK |
| `test_video_editable_export.py` | Ran 7 tests — OK；stderr 中的 `moov atom not found` 是其他旧测试用合成字节夹具产生，不计入真实解码证据 |
| `test_openfilm_adapter.py` | Ran 5 tests — OK |
| `test_video_product_builder.py` | Ran 65 tests — OK；stderr 中的 `moov atom not found` 来自既有合成字节夹具，不计入真实解码证据 |
| `test_video_qa.py` | Ran 20 tests — OK |
| PowerShell AST parse `Parser::ParseFile(Install-OpenMotionStudio.ps1)` | `PowerShell parse: OK` |

以上 6 组测试合计 109 tests passed。真实媒体证据仅为测试生成的短 H.264 MP4 经 FFprobe 和 FFmpeg full decode；并非 OpenMotion Studio 导出的真实产品成片。

**未执行（按要求/环境边界）**：PowerShell 安装脚本、git clone/fetch、npm ci、Studio build、Studio GUI 导入/播放/真实渲染、用户现场 `git apply --check`。本助手未安装依赖，也没有把 Studio GUI 流程报告为通过。
