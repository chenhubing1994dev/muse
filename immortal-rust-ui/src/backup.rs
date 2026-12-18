use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ImmortalBackupBundle {
    pub schema_version: u32,
    pub exported_at_epoch: u64,
    pub files: BTreeMap<String, String>,
}

fn now_epoch() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(1_700_000_000)
}

pub fn data_dir() -> PathBuf {
    if let Ok(raw) = std::env::var("MUSE_IMMORTAL_DATA_DIR") {
        let trimmed = raw.trim();
        if !trimmed.is_empty() {
            return PathBuf::from(trimmed);
        }
    }
    #[cfg(windows)]
    {
        PathBuf::from(r"D:\muse-immortal-rust\test-data")
    }
    #[cfg(not(windows))]
    {
        if let Ok(xdg) = std::env::var("XDG_DATA_HOME") {
            let trimmed = xdg.trim();
            if !trimmed.is_empty() {
                return PathBuf::from(trimmed).join("muse-immortal-rust").join("data");
            }
        }
        if let Ok(home) = std::env::var("HOME") {
            let trimmed = home.trim();
            if !trimmed.is_empty() {
                return PathBuf::from(trimmed)
                    .join(".local")
                    .join("share")
                    .join("muse-immortal-rust")
                    .join("data");
            }
        }
        std::env::temp_dir().join("muse-immortal-rust-data")
    }
}

pub fn tmp_dir() -> PathBuf {
    #[cfg(windows)]
    {
        PathBuf::from(r"D:\muse-immortal-rust\tmp")
    }
    #[cfg(not(windows))]
    {
        std::env::temp_dir().join("muse-immortal-rust-tmp")
    }
}

pub fn backups_dir(base_dir: &Path) -> PathBuf {
    base_dir.join("backups")
}

pub fn latest_backup_path(base_dir: &Path) -> PathBuf {
    backups_dir(base_dir).join("muse_immortal_latest_backup.json")
}

pub fn is_safe_state_filename(name: &str) -> bool {
    name.starts_with("immortal_")
        && name.ends_with(".json")
        && !name.contains('/')
        && !name.contains('\\')
        && !name.contains("..")
}

/// Packs all local `immortal_*.json` state files into a timestamped backup bundle
/// plus `muse_immortal_latest_backup.json` for effortless cross-machine migration.
pub fn export_full_backup(base_dir: &Path) -> Result<(PathBuf, usize), String> {
    std::fs::create_dir_all(base_dir).map_err(|e| format!("无法访问数据目录: {e}"))?;
    let mut files = BTreeMap::new();
    let entries = std::fs::read_dir(base_dir).map_err(|e| format!("扫描数据目录失败: {e}"))?;
    for entry in entries.flatten() {
        let path = entry.path();
        if !path.is_file() {
            continue;
        }
        if let Some(name) = path.file_name().and_then(|n| n.to_str()) {
            if is_safe_state_filename(name) {
                if let Ok(content) = std::fs::read_to_string(&path) {
                    files.insert(name.to_string(), content);
                }
            }
        }
    }

    let out_dir = backups_dir(base_dir);
    std::fs::create_dir_all(&out_dir).map_err(|e| format!("创建备份目录失败: {e}"))?;
    let ts = now_epoch();
    let count = files.len();
    let bundle = ImmortalBackupBundle {
        schema_version: 1,
        exported_at_epoch: ts,
        files,
    };
    let json = serde_json::to_string_pretty(&bundle)
        .map_err(|e| format!("序列化乾坤袋备份失败: {e}"))?;

    let stamped_path = out_dir.join(format!("muse_immortal_backup_{ts}.json"));
    std::fs::write(&stamped_path, &json).map_err(|e| format!("写入时间戳备份失败: {e}"))?;
    std::fs::write(latest_backup_path(base_dir), &json)
        .map_err(|e| format!("更新最新备份失败: {e}"))?;

    // Write a warm, human-readable snapshot summary alongside the JSON bundle
    let count_arr = |fname: &str, key: &str| -> usize {
        bundle
            .files
            .get(fname)
            .and_then(|raw| serde_json::from_str::<serde_json::Value>(raw).ok())
            .and_then(|v| v.get(key).and_then(|a| a.as_array()).map(|a| a.len()))
            .unwrap_or(0)
    };
    let get_u64 = |fname: &str, key: &str| -> u64 {
        bundle
            .files
            .get(fname)
            .and_then(|raw| serde_json::from_str::<serde_json::Value>(raw).ok())
            .and_then(|v| v.get(key).and_then(|n| n.as_u64()))
            .unwrap_or(0)
    };
    let sparks = count_arr("immortal_inspiration_state.json", "sparks");
    let ideas = count_arr("immortal_inspiration_state.json", "fused_ideas");
    let vault = count_arr("immortal_market_state.json", "vault");
    let history = count_arr("immortal_metaphysics_profile.json", "history");
    let sprints = get_u64("immortal_zen_fusion_state.json", "flow_sprints_completed");
    let mins = get_u64("immortal_zen_fusion_state.json", "total_flow_minutes");
    let bond = get_u64("immortal_pet_state.json", "bond_xp");
    let file_names: Vec<&str> = bundle.files.keys().map(|s| s.as_str()).collect();
    let summary = format!(
        "=== Muse 万道修仙 · 乾坤袋成长快照 (BACKUP_SUMMARY.txt) ===\n备份时间戳 (Epoch): {ts}\n归档状态文件数: {count} 个\n\n[真实积累一览]\n- 灵光匣火花: {sparks} 条 ｜ 融合创意: {ideas} 个\n- 藏经阁典籍: {vault} 件\n- 零压力心流: {sprints} 次（累计 {mins} 分钟）\n- 伴生灵宠亲密度: {bond} XP\n- 万象玄学历谱: {history} 条起盘记录\n\n[已打包文件清单]\n{}\n",
        if file_names.is_empty() {
            "（暂无状态文件）".to_string()
        } else {
            file_names.join("\n")
        }
    );
    let _ = std::fs::write(out_dir.join("BACKUP_SUMMARY.txt"), summary);

    Ok((stamped_path, count))
}

/// Restores all validated `immortal_*.json` files from a backup bundle into `base_dir`.
pub fn restore_backup_from_path(bundle_path: &Path, base_dir: &Path) -> Result<usize, String> {
    let raw = std::fs::read_to_string(bundle_path)
        .map_err(|e| format!("读取备份文件失败（{}）: {e}", bundle_path.display()))?;
    let bundle: ImmortalBackupBundle =
        serde_json::from_str(&raw).map_err(|e| format!("备份文件格式无效: {e}"))?;

    for name in bundle.files.keys() {
        if !is_safe_state_filename(name) {
            return Err(format!("安全校验拒绝非法文件名: {name}"));
        }
    }

    std::fs::create_dir_all(base_dir).map_err(|e| format!("创建目标数据目录失败: {e}"))?;
    let mut restored = 0usize;
    for (name, content) in &bundle.files {
        std::fs::write(base_dir.join(name), content)
            .map_err(|e| format!("恢复文件 {name} 失败: {e}"))?;
        restored += 1;
    }
    Ok(restored)
}

pub fn restore_latest_backup(base_dir: &Path) -> Result<usize, String> {
    let latest = latest_backup_path(base_dir);
    if !latest.is_file() {
        return Err("尚未找到最新备份（muse_immortal_latest_backup.json），请先执行一次一键备份。".into());
    }
    restore_backup_from_path(&latest, base_dir)
}

#[derive(Debug, Clone, Default)]
pub struct BackupStatusSummary {
    pub has_latest: bool,
    pub latest_file_count: usize,
    pub latest_size_kb: f64,
    pub snapshot_count: usize,
    pub latest_epoch: Option<u64>,
}

/// Inspects local backup directory without mutating anything.
/// Call on demand (startup, after backup/restore, or manual refresh), never every frame.
pub fn inspect_backup_status(base_dir: &Path) -> BackupStatusSummary {
    let dir = backups_dir(base_dir);
    let mut summary = BackupStatusSummary::default();
    if let Ok(entries) = std::fs::read_dir(&dir) {
        for entry in entries.flatten() {
            if let Some(name) = entry.file_name().to_str() {
                if name.starts_with("muse_immortal_backup_") && name.ends_with(".json") {
                    summary.snapshot_count += 1;
                }
            }
        }
    }
    let latest = latest_backup_path(base_dir);
    if let Ok(meta) = std::fs::metadata(&latest) {
        summary.has_latest = true;
        summary.latest_size_kb = (meta.len() as f64) / 1024.0;
        if let Ok(raw) = std::fs::read_to_string(&latest) {
            if let Ok(bundle) = serde_json::from_str::<ImmortalBackupBundle>(&raw) {
                summary.latest_file_count = bundle.files.len();
                summary.latest_epoch = Some(bundle.exported_at_epoch);
            }
        }
    }
    summary
}

pub fn open_backups_dir(base_dir: &Path) {
    let dir = backups_dir(base_dir);
    let _ = std::fs::create_dir_all(&dir);
    #[cfg(target_os = "windows")]
    {
        let _ = std::process::Command::new("cmd")
            .args(["/C", "start", "", &dir.display().to_string()])
            .spawn();
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn full_backup_and_restore_roundtrips_safely() {
        let tmp = std::env::temp_dir().join(format!("muse_backup_test_{}", now_epoch()));
        let _ = std::fs::remove_dir_all(&tmp);
        std::fs::create_dir_all(&tmp).unwrap();

        std::fs::write(
            tmp.join("immortal_creator_state.json"),
            r#"{"shop_name":"青云铺"}"#,
        )
        .unwrap();
        std::fs::write(
            tmp.join("immortal_inspiration_state.json"),
            r#"{"sparks":[]}"#,
        )
        .unwrap();
        // Unrelated file should not be swept in
        std::fs::write(tmp.join("random_temp.txt"), "ignore me").unwrap();

        let (stamped, count) = export_full_backup(&tmp).expect("backup exported");
        assert_eq!(count, 2);
        assert!(stamped.exists());
        assert!(latest_backup_path(&tmp).exists());

        // Wipe originals and restore
        std::fs::remove_file(tmp.join("immortal_creator_state.json")).unwrap();
        std::fs::remove_file(tmp.join("immortal_inspiration_state.json")).unwrap();

        let restored = restore_latest_backup(&tmp).expect("backup restored");
        assert_eq!(restored, 2);
        let creator_raw = std::fs::read_to_string(tmp.join("immortal_creator_state.json")).unwrap();
        assert!(creator_raw.contains("青云铺"));

        // Verify path traversal filenames are rejected
        assert!(!is_safe_state_filename("../immortal_evil.json"));
        assert!(!is_safe_state_filename("immortal_dir/evil.json"));
        assert!(!is_safe_state_filename("other.json"));
        assert!(is_safe_state_filename("immortal_pet_state.json"));

        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn inspect_backup_status_reports_empty_and_populated_states() {
        let tmp = std::env::temp_dir().join(format!("muse_backup_status_test_{}", now_epoch()));
        let _ = std::fs::remove_dir_all(&tmp);
        std::fs::create_dir_all(&tmp).unwrap();

        let empty = inspect_backup_status(&tmp);
        assert!(!empty.has_latest);
        assert_eq!(empty.snapshot_count, 0);
        assert_eq!(empty.latest_file_count, 0);

        std::fs::write(tmp.join("immortal_pet_state.json"), r#"{"name":"青鸾"}"#).unwrap();
        let _ = export_full_backup(&tmp).expect("backup exported");

        let filled = inspect_backup_status(&tmp);
        assert!(filled.has_latest);
        assert_eq!(filled.snapshot_count, 1);
        assert_eq!(filled.latest_file_count, 1);
        assert!(filled.latest_size_kb > 0.0);
        assert!(filled.latest_epoch.is_some());

        let _ = std::fs::remove_dir_all(&tmp);
    }
}
