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
        if cand.is_dir() {
            return cand;
        }
    }
    if let Ok(cwd) = std::env::current_dir() {
        let cand = cwd.join("src");
        if cand.join("muse").is_dir() {
            return cand;
        }
        if let Some(parent) = cwd.parent() {
            let p_cand = parent.join("src");
            if p_cand.join("muse").is_dir() {
                return p_cand;
            }
        }
    }
    PathBuf::from("src")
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
        for line in reader.lines().map_while(Result::ok) {
            if let Some(rest) = line.strip_prefix("READY ") {
                let mut parts = rest.split_whitespace();
                if let (Some(url), Some(tok)) = (parts.next(), parts.next()) {
                    let _ = tx.send(Ok((url.to_string(), tok.to_string())));
                    return;
                }
            }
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
            Err(e)
        }
        Err(_) => {
            let _ = child.kill();
            Err("本地后端启动超时（15s）".to_string())
        }
    }
}
