use std::io::{BufRead, BufReader};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::mpsc;
use std::thread;
use std::time::Duration;

#[cfg(windows)]
use std::os::windows::process::CommandExt;

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

const EMBEDDED_SERVER_PY: &str = r#"
import sys
from pathlib import Path
from muse.status_api import create_status_server

ws = Path(sys.argv[1])
(ws / "data" / "tasks").mkdir(parents=True, exist_ok=True)
srv, bearer = create_status_server(
    task_db=ws / "data" / "tasks" / "muse.sqlite3",
    progress_db=ws / "data" / "progress.sqlite3",
    capability_db=ws / "data" / "capabilities.sqlite3",
    port=0,
)
print(f"READY http://127.0.0.1:{srv.server_address[1]} {bearer}", flush=True)
try:
    srv.serve_forever()
except KeyboardInterrupt:
    pass
finally:
    srv.server_close()
"#;

pub struct ManagedBackend {
    pub api_url: String,
    pub token: String,
    pub data_dir: PathBuf,
    child: Child,
}

impl Drop for ManagedBackend {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

fn find_python() -> String {
    let candidates = [
        r"D:\venvs\muse_dev\Scripts\python.exe",
        r"D:\MuseVenvs\muse_dev\Scripts\python.exe",
        r"D:\Python312\python.exe",
    ];
    for c in candidates {
        if Path::new(c).is_file() {
            return c.to_string();
        }
    }
    "python".to_string()
}

fn find_muse_src() -> PathBuf {
    if let Ok(env_src) = std::env::var("MUSE_SRC_DIR") {
        let cand = PathBuf::from(env_src);
        if cand.join("muse").is_dir() {
            return cand;
        }
    }
    let mut seeds: Vec<PathBuf> = Vec::new();
    if let Ok(cwd) = std::env::current_dir() {
        seeds.push(cwd);
    }
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            seeds.push(dir.to_path_buf());
        }
    }
    for seed in seeds {
        for anc in seed.ancestors().take(7) {
            let cand = anc.join("src");
            if cand.join("muse").is_dir() {
                return cand;
            }
        }
    }
    if let Ok(root) = std::env::var("MUSE_WORKSPACE_ROOT") {
        let fallback = PathBuf::from(root).join("src");
        if fallback.join("muse").is_dir() {
            return fallback;
        }
    }
    PathBuf::from("src")
}

fn find_bundled_fascon_dll() -> Option<PathBuf> {
    let exe = std::env::current_exe().ok()?;
    let dir = exe.parent()?;
    let direct = dir.join("muse_fascon_core.dll");
    if direct.is_file() {
        return Some(direct);
    }
    let sibling_native = dir.parent()?.join("native").join("muse_fascon_core.dll");
    if sibling_native.is_file() {
        return Some(sibling_native);
    }
    None
}

pub fn start_local_d_drive_backend() -> Result<ManagedBackend, String> {
    let data_dir = std::env::var("MUSE_IMMORTAL_DATA_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from(r"D:\muse-immortal-rust\test-data"));
    let tmp_dir = PathBuf::from(r"D:\muse-immortal-rust\tmp");
    std::fs::create_dir_all(&data_dir)
        .map_err(|e| format!("无法创建 D 盘数据目录 {}: {e}", data_dir.display()))?;
    std::fs::create_dir_all(&tmp_dir).ok();

    let python = find_python();
    let muse_src = find_muse_src();
    if !muse_src.join("muse").is_dir() {
        return Err(format!("未找到 Muse 源码目录: {}", muse_src.display()));
    }

    let mut cmd = Command::new(&python);
    cmd.arg("-c")
        .arg(EMBEDDED_SERVER_PY)
        .arg(&data_dir)
        .env("PYTHONPATH", &muse_src)
        .env("NO_PROXY", "127.0.0.1,localhost,::1")
        .env("TEMP", &tmp_dir)
        .env("TMP", &tmp_dir)
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    if let Some(dll) = find_bundled_fascon_dll() {
        cmd.env("MUSE_FASCON_CORE_LIB", dll);
    }

    #[cfg(windows)]
    {
        cmd.creation_flags(CREATE_NO_WINDOW);
    }

    let mut child = cmd
        .spawn()
        .map_err(|e| format!("启动本地 Muse 后端失败 ({python}): {e}"))?;

    let stdout = child
        .stdout
        .take()
        .ok_or_else(|| "无法读取本地后端 stdout".to_string())?;
    let stderr = child.stderr.take();

    let (tx, rx) = mpsc::channel::<Result<(String, String), String>>();
    thread::spawn(move || {
        let reader = BufReader::new(stdout);
        let mut sent = false;
        for line in reader.lines().map_while(Result::ok) {
            if !sent {
                if let Some(rest) = line.strip_prefix("READY ") {
                    let mut parts = rest.split_whitespace();
                    if let (Some(url), Some(tok)) = (parts.next(), parts.next()) {
                        let _ = tx.send(Ok((url.to_string(), tok.to_string())));
                        sent = true;
                        continue;
                    }
                }
            }
        }
        if sent {
            return;
        }
        let mut err_text = String::new();
        if let Some(se) = stderr {
            let er = BufReader::new(se);
            for l in er.lines().map_while(Result::ok).take(12) {
                err_text.push_str(&l);
                err_text.push('\n');
            }
        }
        let _ = tx.send(Err(format!("本地后端未就绪: {}", err_text.trim())));
    });

    match rx.recv_timeout(Duration::from_secs(15)) {
        Ok(Ok((api_url, token))) => Ok(ManagedBackend {
            api_url,
            token,
            data_dir,
            child,
        }),
        Ok(Err(e)) => {
            let _ = child.kill();
            let _ = std::fs::write(data_dir.join("backend_startup_err.log"), &e);
            Err(e)
        }
        Err(_) => {
            let _ = child.kill();
            let msg = "本地后端启动超时（15s）".to_string();
            let _ = std::fs::write(data_dir.join("backend_startup_err.log"), &msg);
            Err(msg)
        }
    }
}
