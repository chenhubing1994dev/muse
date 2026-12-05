# PENDING_HUMAN — 需人工授权或本机操作事项

- `B-003 Windows 正式常驻服务与登出后自启`：需人工明确授权安装系统服务/开机自启，自主循环不执行。
- `真实社交平台 OAuth 发布与结算回执`：需外部平台凭据与账号授权，自主循环不执行。
- `启用 WASM 插件真实执行`：涉及执行面放开，保持 `execution_enabled=false` fail-closed。
- `历史 GitHub 明文令牌吊销（P2-04）`：需你在 GitHub 后台手动吊销曾出现在 `.git/config` 的旧令牌。
- `疑似敏感配置自查（I5：config/opencode.local.jsonc）`：该文件在 Git 索引中（第 1 行起为本地配置），按安全规则本 Agent 不读取其内容，请人工自查是否含密钥。
- `历史失败任务记录与根目录杂项清理`：不执行删除类操作，保留现场供人工确认。
- `两套 Tauri 壳取舍（RB-003/B2）`：建议保留根目录 `src-tauri/` 为发行壳，见 `docs/design/TAURI_SHELLS_COMPARISON.md`；涉及归档/改指向，需你确认。
- `GitHub 同步（2026-12-06）`：已打开 GitHub Desktop，请审阅 221 项改动后自行提交并推送；注意勿提交 `config/opencode.local.jsonc` 等疑似敏感文件。
