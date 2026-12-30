# 璇玑 · 神血（Ichor）语言集成与渐进迁移基座

本目录承载璇玑（`xuanji-desktop`）的 **Ichor 0.4.0**（100% 纯 Ichor 自举、0% LLVM/Clang/Go/C、零 GC、Octagon DBM 静态验证、原生 x86-64 / Wasm32 双后端）源码与编译产物。

## 已落地的十二个真实模块（随 `xuanji-desktop 0.1.0-73` 发布）

1. **Wasm32 定点物理微引擎（`ichor/xuanji_orbit.ichor` → `ui-prototype/public/wasm/xuanji_orbit.wasm`，1,977 B）**
   - 48 颗宋韵粒子（青瓷 / 熔金 / 朱砂神血）60 FPS 定点物理轨道、鼠标引力与点击波纹。
   - 所有除法均受 Octagon DBM `requires b > 0` 静态契约保护。
   - 已接入 `LocalAtelierMaintenanceModal.svelte` 的「神血工坊」页签，支持免填直出、三态切换与 PNG 直存作品匣。

2. **原生作品匣审计与去重 CLI Sidecar（`ichor/xuanji_vault_audit.ichor` → `ichor/bin/xuanji-vault-audit`，258 KB ELF）**
   - 声明最小能力集 `with fs.Read, fs.Write, sys.Args`（通过 `ichor verify` 与 `ichor audit`）。
   - 使用 Ichor 内置硬件加速 **CRC-32C**、**SHA-256** 与 **RFC 8259 扁平 JSON** 校验，毫秒级扫描 `outputs/`、检测完全重复文件，并支持 `--dedup` 安全物理去重（保留每个 SHA-256 组内首份文件）。
   - 已通过 Tauri 命令 `run_ichor_vault_audit` 与 `dedup_ichor_vault` 接入 Rust 后端、前端 UI 与 Arch `PKGBUILD`（安装至 `/usr/bin/xuanji-vault-audit` 与 `/usr/lib/Xuanji/ichor/bin/xuanji-vault-audit`）。

3. **Wasm32 五音疗疾声律 DSP 引擎（`ichor/xuanji_wuyin_dsp.ichor` → `ui-prototype/public/wasm/xuanji_wuyin_dsp.wasm`，1,558 B）**
   - 100% 纯 Ichor 定点 Bhaskara 正弦 + 432Hz 宫/商/角/徵/羽五音颂钵泛音 + 古琴拨弦包络，在线性内存中直接封装 44 字节 RIFF/WAVE 头与 16-bit PCM 音频（12 秒无损 `.wav` 合成约 **11.45 ms**）。
   - 已接入 `WuyinHealingModal.svelte` 的 `直出纯音` 主路径（异常时自动回退原 JS 路径）。

4. **Wasm32 宋韵青绿山水像素直绘引擎（`ichor/xuanji_ink_landscape.ichor` → `ui-prototype/public/wasm/xuanji_ink_landscape.wasm`，1,846 B）**
   - 100% 纯 Ichor 定点算法，在线性内存中直接逐像素绘制 `640×320`（`819,200 B` RGBA）宋韵青绿山水长卷（暖宣天光、金色落日、三层远近青绿山峦、雾岚、水面波光倒影与朱砂神血方印），单卷渲染仅 **~8.1 ms**。
   - 已接入 `LocalAtelierMaintenanceModal.svelte` 的「神血工坊」页签，支持 `换一卷` 与 `存为画卷` 直存作品匣。

5. **Wasm32 阻尼弹簧平滑滚动微引擎（`ichor/xuanji_smooth_scroll.ichor` → `ui-prototype/public/wasm/xuanji_smooth_scroll.wasm`，744 B）**
   - 100% 纯 Ichor 定点临界阻尼弹簧（支持最多 8 路并发滚动容器），由 `ui-prototype/src/lib/smoothScroll.ts` 全局接管主画面与弹窗滚轮步进，实现 60/120Hz 惯性丝滑滚动并自动保留触控板精度。

6. **Wasm32 五音声律水纹共振引擎（`ichor/xuanji_cymatics.ichor` → `ui-prototype/public/wasm/xuanji_cymatics.wasm`，1,197 B）**
   - 100% 纯 Ichor 定点二维克拉尼驻波干涉算法，实时渲染宫/商/角/徵/羽五音 `256×256` 宋韵青绿鎏金水纹共振图（单帧 ~3.4 ms），已接入「神血工坊」并支持 `存为声纹`。

7. **Wasm32 金石古印篆刻直绘引擎（`ichor/xuanji_seal_carver.ichor` → `ui-prototype/public/wasm/xuanji_seal_carver.wasm`，2,194 B）**
   - 100% 纯 Ichor 仿古斑驳印泥与九宫格篆刻几何算法，支持朱文/白文切换与 `256×256` 像素直绘（~3.5 ms），支持 `存为印章` 直存作品匣；同时原生 `xuanji-vault-audit` 升级支持 `--search <关键词>` 毫秒级文件名与正文极速检索（`search_ichor_vault`）。

8. **Wasm32 二十四节气星盘直绘引擎（`ichor/xuanji_solar_astrolabe.ichor` → `ui-prototype/public/wasm/xuanji_solar_astrolabe.wasm`，1,626 B）**
   - 100% 纯 Ichor 定点天文节气推演与 `320×320` 宋韵铜金青瓷浑天星盘像素直绘（~5.4 ms），支持上一节气 / 今日天象 / 下一节气推演与 `存为星图`。

9. **原生本机算力与工坊脉象探测器（`ichor/xuanji_sys_pulse.ichor` → `ichor/bin/xuanji-sys-pulse`，258 KB ELF）**
   - 100% 纯 Ichor 原生二进制，实测 ~2 ms 读取 Linux 内存占用、可用内存、1 分钟系统负载、运行时间与工坊目录概览，通过 `get_ichor_sys_pulse` 接入「神血工坊」并安装至 `/usr/bin/xuanji-sys-pulse`。

10. **Wasm32 宋韵宣纸流云底纹引擎（`ichor/xuanji_silk_ink.ichor` → `ui-prototype/public/wasm/xuanji_silk_ink.wasm`，1,264 B）**
    - 100% 纯 Ichor 域翘曲双八度 fBm + 洒金宣纸算法，支持青瓷烟雨 / 金箔宣纸 / 丹砂暮云 / 松烟墨韵四色实时绘制 `512×256` 高清底纹（~11 ms）并支持 `存为底纹`。

11. **原生离线宣纸作品册生成器（`ichor/xuanji_gallery_gen.ichor` → `ichor/bin/xuanji-gallery-gen`，258 KB ELF）**
    - 100% 纯 Ichor 原生二进制，亚毫秒级扫描 `outputs/` 全部图片、音视频与离线工具页，直接生成自包含宋韵宣纸作品册 `xuanji-atelier-gallery.html` 并用系统浏览器打开（`build_ichor_gallery`，安装至 `/usr/bin/xuanji-gallery-gen`）。

12. **Wasm32 宋代名窑开片青瓷渲染引擎（`ichor/xuanji_ge_celadon.ichor` → `ui-prototype/public/wasm/xuanji_ge_celadon.wasm`，1,736 B）**
    - 100% 纯 Ichor 整数二维 Voronoi 冰裂纹算法，支持哥窑金丝铁线 / 汝窑天青 / 官窑粉青 / 钧窑窑变四窑釉色实时绘制 `384×256` 高清瓷纹（~14 ms），已接入「神血工坊」并支持 `换开片` 与 `存为瓷纹`。

## 本地重新编译命令

```sh
# 1. 编译 Wasm32 微引擎（星轨 + 五音 DSP + 宋韵山水直绘）
ichor build --target wasm32 ichor/xuanji_orbit.ichor -o ui-prototype/public/wasm/xuanji_orbit.wasm
ichor build --target wasm32 ichor/xuanji_wuyin_dsp.ichor -o ui-prototype/public/wasm/xuanji_wuyin_dsp.wasm
ichor build --target wasm32 ichor/xuanji_ink_landscape.ichor -o ui-prototype/public/wasm/xuanji_ink_landscape.wasm

# 2. 静态验证、权限审计并编译原生 CLI Sidecar
ichor verify ichor/xuanji_vault_audit.ichor
ichor audit ichor/xuanji_vault_audit.ichor
(cd ~/.local/share/ichor-lang && ./build/ichor build --release "$PWD/ichor/xuanji_vault_audit.ichor" -o "$PWD/ichor/bin/xuanji-vault-audit")
cp ichor/bin/xuanji-vault-audit ~/.local/bin/xuanji-vault-audit
```

## 后续渐进替换路线

- **Phase 1（已完成）**：纯计算 Wasm32 星轨微引擎 + 本地文件哈希/去重 Sidecar + Ichor 视觉资产接入。
- **Phase 2（已完成）**：五音疗疾 432Hz 无损 `.wav` DSP 声律合成引擎迁至纯 Ichor Wasm32（1.52 KB / ~11 ms）。
- **Phase 3（已完成）**：宋韵青绿山水 Wasm32 像素直绘引擎（1.80 KB / ~8.1 ms）+ 原生作品匣 `--dedup` 物理去重。
- **Phase 4（下一阶段）**：利用 `std.http` / `std.sqlite` 逐步以 Ichor 原生服务承接本地缓存清扫、索引构建与模型 API 代理；待 `std.gui` / `std.ui` 稳定后评估桌面壳层整体迁移。
