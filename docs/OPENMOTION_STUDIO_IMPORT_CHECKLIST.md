# OpenMotion Studio 导入与渲染验收清单

批次：B399  
固定 OpenMotion 源码：`05a28737dc8e12da3909219b81eda812c99a112e`  
HyperFrames 依赖：`0.9.7`（以 OpenMotion 同一提交的 `package.json` / `package-lock.json` 为准）

> 本清单尚未在 Studio 中实测。每一步都需观察并记录，不得把“导出 ZIP 成功”当作 Studio 导入或渲染通过。
> 导入路径和 500 MB 边界依据 pinned OpenMotion `docs/project-archives.md`（commit `05a28737dc8e12da3909219b81eda812c99a112e`，blob `1f9ca026579a206b5fe1d559cc9110aa26368f58`）：All projects → Import projects；ZIP 与解压内容各不超过 500 MB；导入产生独立副本，不覆盖既有工程。

| 步骤 | 操作 | 预期现象 | 失败处理 / 证据 |
|---|---|---|---|
| 1. 解压检查 | 先复制待测 ZIP 到独立临时目录，再查看文件树 | ZIP 含单一工程根（ZIP 根或唯一外层文件夹），其中有 `index.html`、`hyperframes.json`、`Motion.md`、`muse-openmotion-manifest.json` 和 `assets/`；ZIP 与解压内容各 ≤500 MB；不要求 `film.html` | 缺少任一必需文件即停止；保存 ZIP SHA-256 与文件清单 |
| 2. 配置检查 | 打开 `hyperframes.json` | `$schema` 指向 HyperFrames schema；包含 `registry`、`paths.blocks/components/assets`；`media.autoProxy` 为布尔值 | JSON 解析失败或缺 required 字段即停止；不得自行猜填未知配置 |
| 3. 启动本地 Studio | 按 `scripts/openmotion/Install-OpenMotionStudio.ps1` 安装锁定依赖；启动时使用 `-StartStudio -BackendOrigin http://127.0.0.1:<已有端口>` | 终端显示 Vite 地址，监听地址为 `127.0.0.1`；浏览器能打开本地页面 | 不允许改绑 `0.0.0.0` / 公网地址；API 未启动或依赖缺失时记录阻塞，不启动外部 DB/Redis/S3 |
| 4. 导入 ZIP | Studio → All projects → Import projects → 选择 ZIP | 导入成功并创建独立工程副本；原 Muse 产品目录、ZIP 与原工程不被覆盖 | 报错时保存 Studio 版本、导入日志与截图；不手工删除/覆盖原件 |
| 5. 打开工程 | 从 All projects 打开刚导入的工程 | 画布可打开；`assets/` 媒体不丢失；至少两个源镜头仍是独立片段；字幕、旁白/音乐在各自轨道 | 缺素材、404、空白画布或镜头被压平，记录具体资源路径与轨道截图 |
| 6. 核对时间轴 | 对照 `Motion.md` 和 `muse-openmotion-manifest.json` 的 shot mapping | 镜头顺序、开始时间、持续时间及重叠区间与 Muse manifest 一致 | 记录每个 shot ID 的时间差；超过 1 帧或顺序不同即不通过 |
| 7. 转场核验 | 检查相邻镜头交叠位置；在 Studio UI 中手动应用一个可见转场作为单独对照 | 当前 Muse 导出只保留转场标签与重叠时间元数据，不声称自动生成转场效果；手动添加后必须观察到实际视觉变化 | 若导入后无转场，属预期边界，不得在报告写“自动转场通过”；记录 Studio 实际可用的转场类型与设置 |
| 8. 播放检查 | 播放全片，检查首帧/尾帧、镜头切换、字幕与音频同步 | 无黑屏、丢帧、错序、素材缺失；字幕不遮挡主体；音轨可听且时序合理 | 视觉、声音和版权检查是人工验收，不由 FFprobe 代替 |
| 9. 导出 MP4 | 使用 Studio 的真实导出功能，保存到独立输出目录 | 得到非空 MP4；记录导出时间、Studio 版本、分辨率、帧率和文件大小 | 没有真实 MP4 就不进入 Muse 回流；测试数据/合成字节不能作为渲染证据 |
| 10. Muse 技术回流 | 对导出的 MP4 执行下方命令，报告写到工程目录以外 | 报告 `status=passed`、`render_verified=true`、`publication_approved=false`；FFprobe 与完整解码均 passed；警告能映射到 shot | 任一技术项失败、哈希变化、超限或警告落在时间线之外均不通过 |
| 11. 独立人工签收 | 人工复看完整 MP4 和音轨，确认素材权利、字幕、品牌、镜头连续性，再走 Muse 发布审批 | 技术 QA 与人工创意 QA 分栏记录；未批准前不得发布 | 不允许因 `render_verified=true` 而自动设置发布批准 |

## Muse 回流命令

在 Muse 根目录运行，替换成实际 Studio 输出 MP4、导入工程 manifest 和唯一报告名：

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) 'src')
py -3.11 -m muse.openmotion_render_qa --rendered-mp4 "D:\path\to\studio-export.mp4" --project-manifest "D:\path\to\imported-project\muse-openmotion-manifest.json" --output-report "<MUSE_ROOT>\reports\openmotion-qa\B399_STUDIO_RENDER_QA.json"
```

运行前需确保报告父目录已存在。该命令调用 Muse 的 `inspect_video_file()`：FFprobe 元数据探测与 FFmpeg 全文件解码，并将技术警告按时间区间映射到镜头。报告会绑定源产品 initiative/version 与源哈希、工程文件树哈希/工程版本标识、渲染 MP4 SHA-256。它只判定技术验收；不批准发布，也不替代人工视觉/音频验收。

## 当前未验证边界

- 本轮尚未在 OpenMotion Studio 中导入、播放或真实渲染 Muse ZIP。
- `data-transition-label` 在 pinned HyperFrames Studio 源码中是时间轴 label 元数据，并不会自行产生视觉转场；`data-muse-transition-in/out` 没有上游读取证据，保持 unknown 且不输出。实际视觉效果仍须在 Studio 手动编辑并验收。
- Node 24.20.0 满足 pinned OpenMotion `package.json` 的 `engines.node >=22.18.0`，但 pinned README 的本地运行说明使用 Node 26.11.1。应将 Node 24 的实际 npm ci / build / Studio 运行结果单独记录，不从 engines 匹配推断全功能通过。
