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
    std::env::var("MUSE_IMMORTAL_DATA_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from(r"D:\muse-immortal-rust\test-data"))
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
}
