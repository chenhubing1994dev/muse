# Muse 双客户端合一说明（创富生产力 × 万道修真）

原有的独立修仙桌面端（`immortal-rust-ui` · Muse 灵境）与生产力客户端（`desktop/src-tauri` + `ui-prototype` · Muse 璇玑）现已**完全融合为单一旗舰全平台客户端 `muse-desktop`（MUSE · 创富修真智能工作台）**：

1. **统一真源账本（SSOT）**：双端共用 `data/immortal/immortal.sqlite3`（`muse.immortal_store.ImmortalStore`），过往修为、六维属性、十二大道、本命灵宠与宗门数据零损继承。
2. **以实修真 · 创造价值为首**：通过 `src/muse/eight_meridians_engine.py` 打通软件奇经八脉（任/督/冲/带/阴跷/阳跷/阴维/阳维），每一次真实的深度研究、1080p 视频铸造与四合一便民数字产品交付，都会自动转化为可核验的六维修为、境界渡劫、灵宠进化与利他功德。
3. **统一启动入口**：
   - Linux / macOS：`./scripts/launch_desktop_client.sh`（或系统菜单启动 `MUSE · 创富修真智能工作台`）
   - Windows：`scripts\launch_desktop_client.bat`
