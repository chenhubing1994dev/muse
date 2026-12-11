# PENDING_HUMAN — 需人工授权或本机操作事项

## 仍需人工确认或本机执行的事项

- `B-003 Windows 正式常驻服务与登出后自启`：需人工明确授权安装系统服务/开机自启，自主循环不执行。
- `真实社交平台 OAuth 发布与结算回执`：需外部平台凭据与账号授权，自主循环不执行。
- `启用 WASM 插件真实执行`：涉及执行面放开，保持 `execution_enabled=false` fail-closed。
- `历史 GitHub 明文令牌吊销（P2-04）`：需你在 GitHub 后台手动吊销曾出现在 `.git/config` 的旧令牌。

## 已在 2026-12-11 完成收敛与清债的事项

- `GitHub 远程同步与历史输出瘦身`：已完成 `cd417a6` → `e606843` → `75b4f05` → `db07015` 远端同步至 `origin/main`（历史区间零泄露审计 PASS），并移除 `out/` 与 `outputs/` 下 416 个历史冗余追踪文件（保留 3 处极简静态测试夹具共 0.10 MiB），多轮清债累计释放约 **8.20 GiB** 磁盘空间。

- `疑似敏感配置自查（I5：config/opencode.local.jsonc）`：已从 Git 索引移除并写入 `.gitignore`（本地文件原样保留、未读取内容，仍建议你本机自查是否含密钥）。
- `两套 Tauri 壳取舍（RB-003/B2）`：已明确根目录 `src-tauri/` 为唯一正式发行壳，`README.md` 指向已统一，并在 `desktop/src-tauri/README.md` 标注开发参考用途（保留目录以兼容现有开发/快捷方式脚本）。
- `根目录杂项与高占空间历史冗余清理`：已清除根目录异常文件（`-`、`=`、`@{consecutive_link_misses=0}`）、`data/handoff/` 过期 SQLite 快照（843 MiB）、`reports/backups/`、`reports/qw_smoke/` 旧产物、`backups/` 历史预编辑快照（保留 `backups/memory`），并将全部 12 个过期 Git worktree 清理归零（含未合并改动的 9 个已先完整打包备份至 `artifacts/archive/worktree_salvage_20261211.zip`）。
