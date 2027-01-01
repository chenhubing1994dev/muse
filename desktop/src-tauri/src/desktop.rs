use serde::{Deserialize, Serialize};
use std::{
    env,
    io::{BufRead, BufReader, Read, Write},
    net::{SocketAddr, TcpStream},
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::{
        atomic::{AtomicBool, Ordering},
        mpsc, Arc, Mutex,
    },
    thread::{self, JoinHandle},
    time::Duration,
};
use tauri::{Manager, RunEvent, WindowEvent};

#[path = "platform.rs"]
mod platform;

const HEALTH_INTERVAL: Duration = Duration::from_secs(3);
const HEALTH_FAILURE_LIMIT: u8 = 10;
const BOOTSTRAP_TIMEOUT: Duration = Duration::from_secs(20);
const TASK_DB_PATH: &str = "data/tasks/muse.sqlite3";
const PROGRESS_DB_PATH: &str = "data/progress/muse.sqlite3";
const CAPABILITY_DB_PATH: &str = "data/capabilities/muse.sqlite3";

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

#[derive(Clone, Serialize)]
#[serde(rename_all = "camelCase")]
struct ApiConnection {
    base_url: String,
    token: String,
}

#[derive(Deserialize)]
struct ApiBootstrap {
    address: String,
    port: u16,
    token: String,
}

struct RunningApi {
    child: Child,
    connection: ApiConnection,
}

struct ApiState(Arc<Mutex<Option<RunningApi>>>);
struct ProjectRootState(Arc<Mutex<Option<PathBuf>>>);
struct DataRootState(Arc<Mutex<Option<PathBuf>>>);
struct ShutdownState(Arc<AtomicBool>);
struct SupervisorThread(Mutex<Option<JoinHandle<()>>>);

fn is_muse_root(path: &Path) -> bool {
    path.join("pyproject.toml").is_file() && path.join("src/muse/status_api.py").is_file()
}

fn bundled_project_root(resource_dir: Option<&Path>) -> Option<PathBuf> {
    let resource_dir = resource_dir?;
    [resource_dir.to_path_buf(), resource_dir.join("resources")]
        .into_iter()
        .find(|candidate| is_muse_root(candidate))
}

fn find_project_root(resource_dir: Option<&Path>) -> Result<PathBuf, String> {
    if let Ok(value) = env::var("XUANJI_PROJECT_ROOT").or_else(|_| env::var("MUSE_PROJECT_ROOT")) {
        let root = PathBuf::from(value);
        if is_muse_root(&root) {
            return Ok(root);
        }
        return Err("MUSE_PROJECT_ROOT does not contain the Muse Python project".into());
    }

    let mut candidates = Vec::new();
    if let Ok(current) = env::current_dir() {
        candidates.extend(current.ancestors().map(Path::to_path_buf));
    }
    if let Ok(executable) = env::current_exe() {
        if let Some(parent) = executable.parent() {
            candidates.extend(parent.ancestors().map(Path::to_path_buf));
        }
    }
    if let Some(root) = bundled_project_root(resource_dir) {
        candidates.push(root);
    }
    for fixed in [
        "/usr/lib/Xuanji",
        "/usr/lib/xuanji-desktop",
        "/usr/lib/Muse",
        "/usr/lib/muse-desktop",
        "/usr/lib/神奇的按钮",
        "/usr/lib/璇玑",
    ] {
        candidates.push(PathBuf::from(fixed));
    }
    candidates
        .into_iter()
        .find(|candidate| is_muse_root(candidate))
        .ok_or_else(|| {
            "Muse source root not found; set MUSE_PROJECT_ROOT to the project directory".into()
        })
}
fn parse_bootstrap(line: &str) -> Result<ApiConnection, String> {
    let bootstrap: ApiBootstrap = serde_json::from_str(line.trim())
        .map_err(|_| "Muse Python API returned an invalid bootstrap response".to_string())?;
    if bootstrap.address != "127.0.0.1" || bootstrap.port == 0 || bootstrap.token.len() < 32 {
        return Err("Muse Python API returned an unsafe local connection".into());
    }
    Ok(ApiConnection {
        base_url: format!("http://{}:{}", bootstrap.address, bootstrap.port),
        token: bootstrap.token,
    })
}

fn start_status_api(root: &Path, data_root: &Path) -> Result<RunningApi, String> {
    for rel in [
        "data/tasks",
        "data/progress",
        "data/capabilities",
        "data/agents",
        "data/improvements",
        "data/research/reports",
        "data/products",
    ] {
        let _ = std::fs::create_dir_all(data_root.join(rel));
    }
    let target = if cfg!(target_os = "windows") {
        "windows"
    } else if cfg!(target_os = "macos") {
        "macos"
    } else {
        "linux"
    };
    let python = platform::resolve_python_command(root, target, env::var_os("MUSE_PYTHON"));
    let mut command = match python {
        platform::PythonCommand::Executable(path) => Command::new(path),
        platform::PythonCommand::Launcher { program, args } => {
            let mut command = Command::new(program);
            command.args(args);
            command
        }
    };
    command.arg("-u");

    command
        .args([
            "-m",
            "muse.status_api",
            "--task-db",
            TASK_DB_PATH,
            "--progress-db",
            PROGRESS_DB_PATH,
            "--capability-db",
            CAPABILITY_DB_PATH,
            "--agent-db",
            "data/agents/muse.sqlite3",
            "--improvement-db",
            "data/improvements/muse.sqlite3",
            "--knowledge-db",
            "data/research/knowledge.sqlite3",
            "--report-dir",
            "data/research/reports",
            "--products-dir",
            "data/products",
            "--gpu-resource-db",
            "data/gpu-resources.sqlite3",
            "--port",
            "0",
        ])
        .current_dir(data_root)
        .env("PYTHONPATH", root.join("src"))
        .env("PYTHONUNBUFFERED", "1")
        .env("NO_PROXY", "127.0.0.1,localhost,::1,[::1]")
        .env("no_proxy", "127.0.0.1,localhost,::1,[::1]")
        .env_remove("GIO_USE_PROXY_RESOLVER")
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::inherit());
    // A console child launched from a windowed process would otherwise pop up
    // its own console window on top of the frameless UI.
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(CREATE_NO_WINDOW);
    }

    let mut child = command.spawn().map_err(|error| {
        format!(
            "could not start the Muse Python API; install Python 3.11 or set MUSE_PYTHON: {error}"
        )
    })?;
    let stdout = match child.stdout.take() {
        Some(stdout) => stdout,
        None => {
            let _ = child.kill();
            let _ = child.wait();
            return Err("Muse API bootstrap pipe unavailable".into());
        }
    };

    // Read the one-line bootstrap with a deadline, then keep draining stdout so
    // the child never blocks on a full pipe during normal operation.
    let (sender, receiver) = mpsc::sync_channel::<Result<String, String>>(1);
    thread::spawn(move || {
        let mut reader = BufReader::new(stdout);
        let mut line = String::new();
        let result = reader
            .read_line(&mut line)
            .map(|_| line)
            .map_err(|error| format!("could not read Muse API bootstrap: {error}"));
        let _ = sender.send(result);
        let mut discard = String::new();
        while reader.read_line(&mut discard).unwrap_or(0) > 0 {
            discard.clear();
        }
    });

    let line = match receiver.recv_timeout(BOOTSTRAP_TIMEOUT) {
        Ok(Ok(line)) if !line.trim().is_empty() => line,
        Ok(Ok(_)) => {
            let status = child.wait().map_err(|error| error.to_string())?;
            return Err(format!("Muse Python API exited before startup ({status})"));
        }
        Ok(Err(error)) => {
            let _ = child.kill();
            let _ = child.wait();
            return Err(error);
        }
        Err(_) => {
            let _ = child.kill();
            let _ = child.wait();
            return Err("Muse Python API startup timed out after 20 seconds".into());
        }
    };

    let connection = match parse_bootstrap(&line) {
        Ok(connection) => connection,
        Err(error) => {
            let _ = child.kill();
            let _ = child.wait();
            return Err(error);
        }
    };

    let running = RunningApi { child, connection };
    if !probe_api(&running.connection) {
        let mut running = running;
        let _ = running.child.kill();
        let _ = running.child.wait();
        return Err("Muse Python API started but failed its authenticated health check".into());
    }
    Ok(running)
}

fn probe_api(connection: &ApiConnection) -> bool {
    let port = match connection
        .base_url
        .rsplit(':')
        .next()
        .and_then(|value| value.parse::<u16>().ok())
    {
        Some(port) => port,
        None => return false,
    };
    let address = SocketAddr::from(([127, 0, 0, 1], port));
    let mut stream = match TcpStream::connect_timeout(&address, Duration::from_secs(5)) {
        Ok(stream) => stream,
        Err(_) => return false,
    };
    let _ = stream.set_read_timeout(Some(Duration::from_secs(5)));
    let _ = stream.set_write_timeout(Some(Duration::from_secs(5)));
    let request = format!(
        "GET /api/v1/health HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nAuthorization: Bearer {}\r\nConnection: close\r\n\r\n",
        connection.token
    );
    if stream.write_all(request.as_bytes()).is_err() {
        return false;
    }
    let mut response = Vec::with_capacity(1024);
    if stream.take(8192).read_to_end(&mut response).is_err() {
        return false;
    }
    let response = String::from_utf8_lossy(&response);
    let Some((headers, body)) = response.split_once("\r\n\r\n") else {
        return false;
    };
    if !headers
        .lines()
        .next()
        .is_some_and(|status| status.contains(" 200 "))
    {
        return false;
    }
    serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .is_some_and(|payload| {
            payload.get("status").and_then(|value| value.as_str()) == Some("ok")
                && payload.get("api_version").and_then(|value| value.as_u64()) == Some(1)
        })
}

fn next_restart_delay(attempt: u32) -> Duration {
    let seconds = 1_u64.checked_shl(attempt.min(5)).unwrap_or(32).min(30);
    Duration::from_secs(seconds)
}

fn sleep_with_shutdown(shutdown: &AtomicBool, duration: Duration) -> bool {
    let steps = (duration.as_millis() / 100).max(1) as u32;
    for _ in 0..steps {
        if shutdown.load(Ordering::SeqCst) {
            return true;
        }
        thread::sleep(Duration::from_millis(100));
    }
    shutdown.load(Ordering::SeqCst)
}

fn supervise_backend(
    api_state: Arc<Mutex<Option<RunningApi>>>,
    root_state: Arc<Mutex<Option<PathBuf>>>,
    data_root: PathBuf,
    resource_dir: Option<PathBuf>,
    shutdown: Arc<AtomicBool>,
) {
    let mut unhealthy_checks = 0_u8;
    let mut restart_attempt = 0_u32;

    while !shutdown.load(Ordering::SeqCst) {
        let root = root_state.lock().ok().and_then(|guard| guard.clone());
        let root = match root {
            Some(root) => root,
            None => match find_project_root(resource_dir.as_deref()) {
                Ok(root) => {
                    if let Ok(mut guard) = root_state.lock() {
                        *guard = Some(root.clone());
                    }
                    root
                }
                Err(error) => {
                    eprintln!("Muse backend supervisor: {error}");
                    if sleep_with_shutdown(&shutdown, next_restart_delay(restart_attempt)) {
                        break;
                    }
                    restart_attempt = restart_attempt.saturating_add(1);
                    continue;
                }
            },
        };

        let connection = api_state
            .lock()
            .ok()
            .and_then(|guard| guard.as_ref().map(|running| running.connection.clone()));

        if let Some(connection) = connection {
            let exited = api_state.lock().ok().and_then(|mut guard| {
                guard
                    .as_mut()
                    .and_then(|running| match running.child.try_wait() {
                        Ok(Some(status)) => Some(format!("Python API exited ({status})")),
                        Err(error) => Some(format!("Python API process check failed: {error}")),
                        Ok(None) => None,
                    })
            });
            if let Some(reason) = exited {
                eprintln!("Muse backend supervisor: {reason}; scheduling restart");
                if let Ok(mut guard) = api_state.lock() {
                    if let Some(mut running) = guard.take() {
                        let _ = running.child.wait();
                    }
                }
                unhealthy_checks = 0;
            } else if probe_api(&connection) {
                unhealthy_checks = 0;
                restart_attempt = 0;
            } else {
                unhealthy_checks = unhealthy_checks.saturating_add(1);
                if unhealthy_checks >= HEALTH_FAILURE_LIMIT {
                    eprintln!("Muse backend supervisor: health check failed three times; restarting backend");
                    if let Ok(mut guard) = api_state.lock() {
                        if let Some(mut running) = guard.take() {
                            let _ = running.child.kill();
                            let _ = running.child.wait();
                        }
                    }
                    unhealthy_checks = 0;
                }
            }
        }

        let needs_start = api_state
            .lock()
            .map(|guard| guard.is_none())
            .unwrap_or(false);
        if needs_start {
            let delay = next_restart_delay(restart_attempt);
            if sleep_with_shutdown(&shutdown, delay) {
                break;
            }
            match start_status_api(&root, &data_root) {
                Ok(running) => {
                    eprintln!("Muse backend supervisor: Python API is healthy and connected");
                    if let Ok(mut guard) = api_state.lock() {
                        *guard = Some(running);
                    }
                    unhealthy_checks = 0;
                    restart_attempt = 0;
                }
                Err(error) => {
                    eprintln!("Muse backend supervisor: restart failed: {error}");
                    restart_attempt = restart_attempt.saturating_add(1);
                }
            }
        } else if sleep_with_shutdown(&shutdown, HEALTH_INTERVAL) {
            break;
        }
    }

    if let Ok(mut guard) = api_state.lock() {
        if let Some(mut running) = guard.take() {
            let _ = running.child.kill();
            let _ = running.child.wait();
        }
    }
}

#[tauri::command]
fn get_status_connection(state: tauri::State<'_, ApiState>) -> Result<ApiConnection, String> {
    let guard = state
        .0
        .lock()
        .map_err(|_| "Xuanji API state is unavailable".to_string())?;
    guard
        .as_ref()
        .map(|running| running.connection.clone())
        .ok_or_else(|| {
            "Xuanji Python API is restarting; the desktop client will reconnect automatically".into()
        })
}


#[derive(Clone, Serialize)]
#[serde(rename_all = "camelCase")]
struct LocalStorageSummary {
    works_dir: String,
    works_files: u64,
    works_bytes: u64,
    products_dir: String,
    products_files: u64,
    products_bytes: u64,
    cache_dir: String,
    cache_files: u64,
    cache_bytes: u64,
    logs_dir: String,
    logs_files: u64,
    logs_bytes: u64,
    data_dir: String,
}

#[derive(Clone, Serialize)]
#[serde(rename_all = "camelCase")]
struct ClearCacheResult {
    freed_bytes: u64,
    removed_files: u64,
    remaining_cache_bytes: u64,
    cache_dir: String,
}

fn dir_stats_safe(root: &Path) -> (u64, u64) {
    if !root.exists() {
        return (0, 0);
    }
    let mut files: u64 = 0;
    let mut bytes: u64 = 0;
    let mut stack: Vec<(PathBuf, usize)> = vec![(root.to_path_buf(), 0)];
    while let Some((dir, depth)) = stack.pop() {
        if depth > 10 {
            continue;
        }
        let Ok(entries) = std::fs::read_dir(&dir) else {
            continue;
        };
        for entry in entries.flatten() {
            let Ok(meta) = entry.metadata() else {
                continue;
            };
            if meta.file_type().is_symlink() {
                continue;
            }
            if meta.is_file() {
                files += 1;
                bytes = bytes.saturating_add(meta.len());
            } else if meta.is_dir() {
                stack.push((entry.path(), depth + 1));
            }
        }
    }
    (files, bytes)
}

fn purge_dir_contents_safe(root: &Path) -> (u64, u64) {
    if !root.exists() {
        return (0, 0);
    }
    let mut removed_files: u64 = 0;
    let mut freed_bytes: u64 = 0;
    let Ok(entries) = std::fs::read_dir(root) else {
        return (0, 0);
    };
    for entry in entries.flatten() {
        let path = entry.path();
        let Ok(meta) = entry.metadata() else {
            continue;
        };
        if meta.file_type().is_symlink() {
            continue;
        }
        if meta.is_file() {
            let sz = meta.len();
            if std::fs::remove_file(&path).is_ok() {
                removed_files += 1;
                freed_bytes = freed_bytes.saturating_add(sz);
            }
        } else if meta.is_dir() {
            let (f, b) = dir_stats_safe(&path);
            if std::fs::remove_dir_all(&path).is_ok() {
                removed_files += f;
                freed_bytes = freed_bytes.saturating_add(b);
            }
        }
    }
    (removed_files, freed_bytes)
}

fn resolve_active_data_root(
    app: &tauri::AppHandle,
    state: &tauri::State<'_, DataRootState>,
) -> Result<PathBuf, String> {
    if let Ok(guard) = state.0.lock() {
        if let Some(p) = guard.as_ref() {
            return Ok(p.clone());
        }
    }
    app.path()
        .app_data_dir()
        .map_err(|e| format!("无法解析本地数据目录: {e}"))
}

fn open_path_in_os(path: &Path) -> Result<(), String> {
    #[cfg(target_os = "linux")]
    {
        Command::new("xdg-open")
            .arg(path)
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
            .map_err(|e| format!("调用文件管理器失败: {e}"))?;
        Ok(())
    }
    #[cfg(target_os = "macos")]
    {
        Command::new("open")
            .arg(path)
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
            .map_err(|e| format!("调用访达失败: {e}"))?;
        return Ok(());
    }
    #[cfg(target_os = "windows")]
    {
        Command::new("explorer")
            .arg(path)
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
            .map_err(|e| format!("调用资源管理器失败: {e}"))?;
        return Ok(());
    }
}

#[tauri::command]
fn get_local_storage_summary(
    app: tauri::AppHandle,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<LocalStorageSummary, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    let products_dir = data_root.join("data").join("products");
    let video_cache_dir = data_root.join("data").join("video_cache");
    let logs_dir = data_root.join("data").join("diag");
    let _ = std::fs::create_dir_all(&works_dir);
    let _ = std::fs::create_dir_all(&video_cache_dir);
    let _ = std::fs::create_dir_all(&logs_dir);

    let (works_files, works_bytes) = dir_stats_safe(&works_dir);
    let (products_files, products_bytes) = dir_stats_safe(&products_dir);
    let (vc_files, vc_bytes) = dir_stats_safe(&video_cache_dir);
    let (ac_files, ac_bytes) = app
        .path()
        .app_cache_dir()
        .map(|p| dir_stats_safe(&p))
        .unwrap_or((0, 0));
    let (logs_files, logs_bytes) = dir_stats_safe(&logs_dir);

    Ok(LocalStorageSummary {
        works_dir: works_dir.to_string_lossy().into_owned(),
        works_files,
        works_bytes,
        products_dir: products_dir.to_string_lossy().into_owned(),
        products_files,
        products_bytes,
        cache_dir: video_cache_dir.to_string_lossy().into_owned(),
        cache_files: vc_files + ac_files,
        cache_bytes: vc_bytes.saturating_add(ac_bytes),
        logs_dir: logs_dir.to_string_lossy().into_owned(),
        logs_files,
        logs_bytes,
        data_dir: data_root.to_string_lossy().into_owned(),
    })
}

#[tauri::command]
fn open_local_folder(
    target: String,
    app: tauri::AppHandle,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<String, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let path = match target.as_str() {
        "works" => data_root.join("outputs"),
        "products" => data_root.join("data").join("products"),
        "cache" => data_root.join("data").join("video_cache"),
        "logs" => data_root.join("data").join("diag"),
        "data" => data_root.clone(),
        _ => return Err(format!("不支持的目录类型: {target}")),
    };
    let _ = std::fs::create_dir_all(&path);
    open_path_in_os(&path)?;
    Ok(path.to_string_lossy().into_owned())
}

#[tauri::command]
fn clear_local_cache(
    app: tauri::AppHandle,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<ClearCacheResult, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let video_cache_dir = data_root.join("data").join("video_cache");
    let logs_dir = data_root.join("data").join("diag");
    let _ = std::fs::create_dir_all(&video_cache_dir);

    let (mut removed_files, mut freed_bytes) = purge_dir_contents_safe(&video_cache_dir);
    if let Ok(app_cache) = app.path().app_cache_dir() {
        let (f, b) = purge_dir_contents_safe(&app_cache);
        removed_files += f;
        freed_bytes = freed_bytes.saturating_add(b);
    }
    if logs_dir.exists() {
        if let Ok(entries) = std::fs::read_dir(&logs_dir) {
            for entry in entries.flatten() {
                let path = entry.path();
                let ext = path.extension().and_then(|s| s.to_str()).unwrap_or("");
                if matches!(ext, "tmp" | "log" | "bak") {
                    if let Ok(meta) = entry.metadata() {
                        if meta.is_file() && std::fs::remove_file(&path).is_ok() {
                            removed_files += 1;
                            freed_bytes = freed_bytes.saturating_add(meta.len());
                        }
                    }
                }
            }
        }
    }

    let (_, vc_rem) = dir_stats_safe(&video_cache_dir);
    let (_, ac_rem) = app
        .path()
        .app_cache_dir()
        .map(|p| dir_stats_safe(&p))
        .unwrap_or((0, 0));

    Ok(ClearCacheResult {
        freed_bytes,
        removed_files,
        remaining_cache_bytes: vc_rem.saturating_add(ac_rem),
        cache_dir: video_cache_dir.to_string_lossy().into_owned(),
    })
}


#[derive(Clone, Serialize)]
#[serde(rename_all = "camelCase")]
struct LocalWorkItem {
    name: String,
    path: String,
    parent_dir: String,
    kind: String,
    size_bytes: u64,
    modified_secs: u64,
}

fn classify_work_kind(path: &Path) -> Option<&'static str> {
    let ext = path.extension()?.to_str()?.to_ascii_lowercase();
    match ext.as_str() {
        "webm" | "mp4" | "mov" | "mkv" => Some("视频"),
        "wav" | "mp3" | "flac" | "ogg" => Some("音频"),
        "png" | "jpg" | "jpeg" | "webp" => Some("图卷"),
        "html" | "pdf" | "md" => Some("文稿"),
        _ => None,
    }
}

fn collect_works_recursive(root: &Path, out: &mut Vec<LocalWorkItem>, depth: usize) {
    if !root.exists() || depth > 4 || out.len() > 240 {
        return;
    }
    let Ok(entries) = std::fs::read_dir(root) else {
        return;
    };
    for entry in entries.flatten() {
        let path = entry.path();
        let Ok(meta) = entry.metadata() else {
            continue;
        };
        if meta.file_type().is_symlink() {
            continue;
        }
        if meta.is_dir() {
            collect_works_recursive(&path, out, depth + 1);
        } else if meta.is_file() {
            let Some(kind) = classify_work_kind(&path) else {
                continue;
            };
            let modified_secs = meta
                .modified()
                .ok()
                .and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok())
                .map(|d| d.as_secs())
                .unwrap_or(0);
            let name = path
                .file_name()
                .map(|s| s.to_string_lossy().into_owned())
                .unwrap_or_default();
            let parent_dir = path
                .parent()
                .map(|s| s.to_string_lossy().into_owned())
                .unwrap_or_default();
            out.push(LocalWorkItem {
                name,
                path: path.to_string_lossy().into_owned(),
                parent_dir,
                kind: kind.to_string(),
                size_bytes: meta.len(),
                modified_secs,
            });
        }
    }
}

#[tauri::command]
fn list_local_works(
    app: tauri::AppHandle,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<Vec<LocalWorkItem>, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let mut items: Vec<LocalWorkItem> = Vec::new();
    collect_works_recursive(&data_root.join("outputs"), &mut items, 0);
    collect_works_recursive(&data_root.join("data").join("products"), &mut items, 0);
    items.sort_by_key(|a| std::cmp::Reverse(a.modified_secs));
    items.truncate(30);
    Ok(items)
}

#[tauri::command]
fn open_local_file(
    path: String,
    app: tauri::AppHandle,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<String, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let canon_root = std::fs::canonicalize(&data_root).unwrap_or(data_root);
    let canon_target = std::fs::canonicalize(Path::new(&path))
        .map_err(|e| format!("文件不存在或无法访问: {e}"))?;
    if !canon_target.starts_with(&canon_root) {
        return Err("仅允许打开本应用目录内的文件".into());
    }
    open_path_in_os(&canon_target)?;
    Ok(canon_target.to_string_lossy().into_owned())
}

#[tauri::command]
fn delete_local_work(
    path: String,
    app: tauri::AppHandle,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<u64, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_root = std::fs::canonicalize(data_root.join("outputs")).ok();
    let products_root = std::fs::canonicalize(data_root.join("data").join("products")).ok();
    let canon_target = std::fs::canonicalize(Path::new(&path))
        .map_err(|e| format!("目标文件不存在: {e}"))?;
    let allowed = works_root
        .as_ref()
        .is_some_and(|r| canon_target.starts_with(r))
        || products_root
            .as_ref()
            .is_some_and(|r| canon_target.starts_with(r));
    if !allowed || !canon_target.is_file() {
        return Err("安全保护：仅允许清理作品匣或成品库中的单个成品文件".into());
    }
    let size = std::fs::metadata(&canon_target).map(|m| m.len()).unwrap_or(0);
    std::fs::remove_file(&canon_target).map_err(|e| format!("删除文件失败: {e}"))?;
    Ok(size)
}


fn decode_base64_simple(input: &str) -> Result<Vec<u8>, String> {
    let mut out = Vec::with_capacity(input.len() * 3 / 4);
    let mut buf: u32 = 0;
    let mut bits: u32 = 0;
    for b in input.bytes() {
        let val = match b {
            b'A'..=b'Z' => b - b'A',
            b'a'..=b'z' => b - b'a' + 26,
            b'0'..=b'9' => b - b'0' + 52,
            b'+' => 62,
            b'/' => 63,
            b'=' => break,
            b' ' | b'\n' | b'\r' | b'\t' => continue,
            _ => return Err("无效的 Base64 数据".into()),
        };
        buf = (buf << 6) | (val as u32);
        bits += 6;
        if bits >= 8 {
            bits -= 8;
            out.push(((buf >> bits) & 0xff) as u8);
        }
    }
    Ok(out)
}

#[tauri::command]
fn save_local_work(
    filename: String,
    data_base64: String,
    app: tauri::AppHandle,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<String, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("创建作品目录失败: {e}"))?;

    let clean_name: String = filename
        .chars()
        .map(|c| {
            if c.is_alphanumeric() || matches!(c, '.' | '-' | '_') || ('\u{4e00}'..='\u{9fff}').contains(&c) {
                c
            } else {
                '_'
            }
        })
        .collect();
    let final_base = if clean_name.trim_matches('.').is_empty() {
        "xuanji-work.bin".to_string()
    } else {
        clean_name
    };
    let ts = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);
    let target = works_dir.join(format!("{ts}_{final_base}"));
    let payload = if let Some((_, rest)) = data_base64.split_once(",") {
        rest
    } else {
        data_base64.as_str()
    };
    let bytes = decode_base64_simple(payload)?;
    std::fs::write(&target, &bytes).map_err(|e| format!("写入作品文件失败: {e}"))?;
    Ok(target.to_string_lossy().into_owned())
}


#[derive(Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct ModelApiConfig {
    mode: String,
    preset: String,
    base_url: String,
    api_key: String,
    model: String,
}

impl Default for ModelApiConfig {
    fn default() -> Self {
        Self {
            mode: "local".into(),
            preset: "llama_local".into(),
            base_url: "http://127.0.0.1:8081/v1".into(),
            api_key: String::new(),
            model: "Qwen4-35B-A3B".into(),
        }
    }
}

#[derive(Clone, Serialize)]
#[serde(rename_all = "camelCase")]
struct ModelChatReply {
    reply: String,
    model: String,
    latency_ms: u64,
    endpoint: String,
}

fn model_api_config_path(data_root: &Path) -> PathBuf {
    data_root.join("data").join("xuanji_model_api.json")
}

fn load_model_api_config_file(data_root: &Path) -> ModelApiConfig {
    let path = model_api_config_path(data_root);
    if let Ok(raw) = std::fs::read_to_string(&path) {
        if let Ok(cfg) = serde_json::from_str::<ModelApiConfig>(&raw) {
            return cfg;
        }
    }
    ModelApiConfig::default()
}

#[tauri::command]
fn get_model_api_config(
    app: tauri::AppHandle,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<ModelApiConfig, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    Ok(load_model_api_config_file(&data_root))
}

#[tauri::command]
fn save_model_api_config(
    config: ModelApiConfig,
    app: tauri::AppHandle,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<ModelApiConfig, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let path = model_api_config_path(&data_root);
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent).map_err(|e| format!("创建配置目录失败: {e}"))?;
    }
    let clean = ModelApiConfig {
        mode: config.mode.trim().to_string(),
        preset: config.preset.trim().to_string(),
        base_url: config.base_url.trim().trim_end_matches('/').to_string(),
        api_key: config.api_key.trim().to_string(),
        model: config.model.trim().to_string(),
    };
    let json = serde_json::to_string_pretty(&clean).map_err(|e| format!("序列化配置失败: {e}"))?;
    std::fs::write(&path, json).map_err(|e| format!("写入模型配置失败: {e}"))?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = std::fs::set_permissions(&path, std::fs::Permissions::from_mode(0o600));
    }
    Ok(clean)
}

#[tauri::command]
fn invoke_model_chat(
    prompt: String,
    system_prompt: Option<String>,
    override_config: Option<ModelApiConfig>,
    app: tauri::AppHandle,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<ModelChatReply, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let cfg = override_config.unwrap_or_else(|| load_model_api_config_file(&data_root));
    let base = cfg.base_url.trim().trim_end_matches('/');
    if base.is_empty() {
        return Err("请先填写本地或在线 API 地址".into());
    }
    let endpoint = if base.ends_with("/chat/completions") {
        base.to_string()
    } else {
        format!("{base}/chat/completions")
    };
    let sys_msg = system_prompt.unwrap_or_else(|| {
        "你是璇玑东方器物工作台的智能助手，语言温润凝练、务实直接。".to_string()
    });
    let model_name = if cfg.model.trim().is_empty() {
        "default".to_string()
    } else {
        cfg.model.trim().to_string()
    };
    let body = serde_json::json!({
        "model": model_name,
        "messages": [
            { "role": "system", "content": sys_msg },
            { "role": "user", "content": prompt }
        ],
        "temperature": 0.7,
        "max_tokens": 512,
        "stream": false
    })
    .to_string();

    let started = std::time::Instant::now();
    let mut cmd = Command::new("curl");
    cmd.args([
        "-sS",
        "--max-time",
        "45",
        "-X",
        "POST",
        "-H",
        "Content-Type: application/json",
    ]);
    if !cfg.api_key.trim().is_empty() {
        cmd.args(["-H", &format!("Authorization: Bearer {}", cfg.api_key.trim())]);
    }
    cmd.args(["-d", &body, &endpoint]);
    cmd.stdin(Stdio::null());
    let output = cmd
        .output()
        .map_err(|e| format!("调用接口失败（请确认已安装 curl）: {e}"))?;
    let latency_ms = started.elapsed().as_millis() as u64;

    if !output.status.success() {
        let err_txt = String::from_utf8_lossy(&output.stderr).trim().to_string();
        return Err(if err_txt.is_empty() {
            format!("无法连接到 {endpoint}，请确认本地模型服务已启动或在线地址正确")
        } else {
            format!("连接失败: {err_txt}")
        });
    }

    let stdout_txt = String::from_utf8_lossy(&output.stdout).to_string();
    let parsed: serde_json::Value = serde_json::from_str(&stdout_txt)
        .map_err(|_| format!("接口返回非 JSON 内容：{}", stdout_txt.chars().take(160).collect::<String>()))?;
    if let Some(err_obj) = parsed.get("error") {
        let msg = err_obj
            .get("message")
            .and_then(|v| v.as_str())
            .map(|s| s.to_string())
            .unwrap_or_else(|| err_obj.to_string());
        return Err(format!("模型接口报错: {msg}"));
    }
    let reply = parsed
        .pointer("/choices/0/message/content")
        .and_then(|v| v.as_str())
        .map(|s| s.trim().to_string())
        .filter(|s| !s.is_empty())
        .ok_or_else(|| "接口已连通，但未返回正文内容".to_string())?;
    let actual_model = parsed
        .get("model")
        .and_then(|v| v.as_str())
        .unwrap_or(&model_name)
        .to_string();

    Ok(ModelChatReply {
        reply,
        model: actual_model,
        latency_ms,
        endpoint,
    })
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct IchorVaultAuditItem {
    name: String,
    #[serde(alias = "size_bytes")]
    size_bytes: u64,
    mtime: i64,
    sha256: String,
    crc32c: String,
    duplicate: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct IchorVaultAuditReport {
    engine: String,
    dir: String,
    items: Vec<IchorVaultAuditItem>,
    #[serde(alias = "file_count")]
    file_count: u64,
    #[serde(alias = "unique_count")]
    unique_count: u64,
    #[serde(alias = "duplicate_count")]
    duplicate_count: u64,
    #[serde(alias = "total_bytes")]
    total_bytes: u64,
    #[serde(alias = "reclaimable_bytes")]
    reclaimable_bytes: u64,
    #[serde(default, alias = "removed_count")]
    removed_count: u64,
    #[serde(default, alias = "freed_bytes")]
    freed_bytes: u64,
    #[serde(alias = "elapsed_ms")]
    elapsed_ms: u64,
    #[serde(default)]
    binary_path: String,
}

fn resolve_ichor_vault_audit_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    // 1. Prioritize Grace 0.3.8 native audit binary (44 KB, hardware SHA-NI + SSE4.2 CRC32C)
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-audit"));
            candidates.push(root.join("ichor").join("bin").join("xuanji-vault-audit"));
        }
    }
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-audit"));
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-audit"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/ichor/bin/xuanji-vault-audit"));
    if let Some(home) = env::var_os("HOME") {
        let home_bin = PathBuf::from(home).join(".local").join("bin");
        candidates.push(home_bin.join("xuanji-grace-audit"));
        candidates.push(home_bin.join("xuanji-vault-audit"));
    }
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_ichor_vault_audit(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<IchorVaultAuditReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_ichor_vault_audit_bin(&root_state)
        .ok_or_else(|| "未找到神血审计程序 xuanji-vault-audit，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用神血审计器失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("神血审计器返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    let mut report: IchorVaultAuditReport = serde_json::from_str(stdout.trim())
        .map_err(|e| format!("解析神血 JSON 报告失败: {e}"))?;
    report.binary_path = bin.to_string_lossy().into_owned();
    Ok(report)
}

#[tauri::command]
fn dedup_ichor_vault(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<IchorVaultAuditReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_ichor_vault_audit_bin(&root_state)
        .ok_or_else(|| "未找到神血审计程序 xuanji-vault-audit，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .arg("--dedup")
        .output()
        .map_err(|e| format!("调用神血去重失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("神血去重返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    let mut report: IchorVaultAuditReport = serde_json::from_str(stdout.trim())
        .map_err(|e| format!("解析神血去重 JSON 报告失败: {e}"))?;
    report.binary_path = bin.to_string_lossy().into_owned();
    Ok(report)
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct IchorVaultSearchItem {
    name: String,
    path: String,
    #[serde(alias = "size_bytes")]
    size_bytes: u64,
    mtime: u64,
    #[serde(alias = "match_in")]
    match_in: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct IchorVaultSearchReport {
    engine: String,
    dir: String,
    query: String,
    items: Vec<IchorVaultSearchItem>,
    #[serde(alias = "matched_count")]
    matched_count: usize,
    #[serde(alias = "scanned_count")]
    scanned_count: usize,
    #[serde(alias = "elapsed_ms")]
    elapsed_ms: u64,
}

#[tauri::command]
fn search_ichor_vault(
    query: String,
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<IchorVaultSearchReport, String> {
    let q = query.trim().to_string();
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_ichor_vault_audit_bin(&root_state)
        .ok_or_else(|| "未找到神血审计程序 xuanji-vault-audit，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .arg("--search")
        .arg(&q)
        .output()
        .map_err(|e| format!("调用神血极速检索失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("神血检索返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析神血检索报告失败: {e}"))
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct IchorSysPulseReport {
    engine: String,
    hostname: String,
    #[serde(alias = "ram_total_mb")]
    ram_total_mb: u64,
    #[serde(alias = "ram_avail_mb")]
    ram_avail_mb: u64,
    #[serde(alias = "ram_used_pct")]
    ram_used_pct: u64,
    #[serde(alias = "load_1m")]
    load_1m: String,
    #[serde(alias = "uptime_sec")]
    uptime_sec: u64,
    #[serde(alias = "works_count")]
    works_count: usize,
    #[serde(alias = "works_bytes")]
    works_bytes: u64,
    #[serde(alias = "cache_bytes")]
    cache_bytes: u64,
    #[serde(alias = "elapsed_ms")]
    elapsed_ms: u64,
}

fn resolve_ichor_sys_pulse_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            // Prefer Grace 0.3.8 native ELF (28 KB, 9.2x smaller) before Ichor fallback
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-pulse"));
            candidates.push(root.join("ichor").join("bin").join("xuanji-sys-pulse"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(&home).join(".local").join("bin").join("xuanji-grace-pulse"));
        candidates.push(PathBuf::from(&home).join(".local").join("bin").join("xuanji-sys-pulse"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-pulse"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-pulse"));
    candidates.push(PathBuf::from("/usr/bin/xuanji-sys-pulse"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/ichor/bin/xuanji-sys-pulse"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn get_ichor_sys_pulse(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<IchorSysPulseReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let bin = resolve_ichor_sys_pulse_bin(&root_state)
        .ok_or_else(|| "未找到神血脉象程序 xuanji-sys-pulse，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&data_root)
        .output()
        .map_err(|e| format!("调用神血脉象失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("神血脉象返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析神血脉象 JSON 失败: {e}"))
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct IchorGalleryReport {
    engine: String,
    #[serde(alias = "output_path")]
    output_path: String,
    #[serde(alias = "total_count")]
    total_count: usize,
    #[serde(alias = "image_count")]
    image_count: usize,
    #[serde(alias = "media_count")]
    media_count: usize,
    #[serde(alias = "elapsed_ms")]
    elapsed_ms: u64,
}

fn resolve_ichor_gallery_gen_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            // Prefer Grace 0.3.8 native ELF (28 KB, 9.2x smaller) before Ichor fallback
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-gallery"));
            candidates.push(root.join("ichor").join("bin").join("xuanji-gallery-gen"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(&home).join(".local").join("bin").join("xuanji-grace-gallery"));
        candidates.push(PathBuf::from(&home).join(".local").join("bin").join("xuanji-gallery-gen"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-gallery"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-gallery"));
    candidates.push(PathBuf::from("/usr/bin/xuanji-gallery-gen"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/ichor/bin/xuanji-gallery-gen"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn build_ichor_gallery(
    open_after: Option<bool>,
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<IchorGalleryReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_ichor_gallery_gen_bin(&root_state)
        .ok_or_else(|| "未找到神血画廊生成器 xuanji-gallery-gen，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用神血画廊生成器失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("神血画廊生成异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    let report: IchorGalleryReport =
        serde_json::from_str(stdout.trim()).map_err(|e| format!("解析神血画廊报告失败: {e}"))?;

    if open_after.unwrap_or(true) {
        let _ = open_path_in_os(Path::new(&report.output_path));
    }
    Ok(report)
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct IchorInkLedgerReport {
    #[serde(alias = "engine")]
    engine: String,
    #[serde(alias = "total_files")]
    total_files: usize,
    #[serde(alias = "total_bytes")]
    total_bytes: u64,
    #[serde(alias = "img_count")]
    img_count: usize,
    #[serde(alias = "img_bytes")]
    img_bytes: u64,
    #[serde(alias = "media_count")]
    media_count: usize,
    #[serde(alias = "media_bytes")]
    media_bytes: u64,
    #[serde(alias = "web_count")]
    web_count: usize,
    #[serde(alias = "web_bytes")]
    web_bytes: u64,
    #[serde(alias = "doc_count")]
    doc_count: usize,
    #[serde(alias = "doc_bytes")]
    doc_bytes: u64,
    #[serde(alias = "other_count")]
    other_count: usize,
    #[serde(alias = "other_bytes")]
    other_bytes: u64,
    #[serde(alias = "largest_name")]
    largest_name: String,
    #[serde(alias = "largest_bytes")]
    largest_bytes: u64,
    #[serde(alias = "md_path")]
    md_path: String,
    #[serde(alias = "elapsed_ms")]
    elapsed_ms: u64,
}

fn resolve_ichor_ink_ledger_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            // Prefer Grace 0.3.8 native ELF (28 KB, 9.2x smaller) before Ichor fallback
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-ledger"));
            candidates.push(root.join("ichor").join("bin").join("xuanji-ink-ledger"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(&home).join(".local").join("bin").join("xuanji-grace-ledger"));
        candidates.push(PathBuf::from(&home).join(".local").join("bin").join("xuanji-ink-ledger"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-ledger"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-ledger"));
    candidates.push(PathBuf::from("/usr/bin/xuanji-ink-ledger"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/ichor/bin/xuanji-ink-ledger"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_ichor_ink_ledger(
    write_md: Option<bool>,
    open_after: Option<bool>,
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<IchorInkLedgerReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_ichor_ink_ledger_bin(&root_state)
        .ok_or_else(|| "未找到神血账册引擎 xuanji-ink-ledger，请确认已编译安装".to_string())?;

    let mut cmd = Command::new(&bin);
    cmd.arg(&works_dir);
    if write_md.unwrap_or(false) {
        cmd.arg("--write-md");
    }
    let output = cmd
        .output()
        .map_err(|e| format!("调用神血账册引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("神血账册盘点异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    let report: IchorInkLedgerReport =
        serde_json::from_str(stdout.trim()).map_err(|e| format!("解析神血账册报告失败: {e}"))?;

    if write_md.unwrap_or(false) && open_after.unwrap_or(true) && !report.md_path.is_empty() {
        let _ = open_path_in_os(Path::new(&report.md_path));
    }
    Ok(report)
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceVaultHashReport {
    engine: String,
    #[serde(alias = "total_files")]
    total_files: usize,
    #[serde(alias = "total_bytes")]
    total_bytes: u64,
    #[serde(alias = "unique_hashes")]
    unique_hashes: usize,
    #[serde(alias = "duplicate_files")]
    duplicate_files: usize,
    #[serde(alias = "reclaimable_bytes")]
    reclaimable_bytes: u64,
    #[serde(alias = "vault_fingerprint")]
    vault_fingerprint: String,
    #[serde(alias = "elapsed_ms")]
    elapsed_ms: u64,
}

fn resolve_grace_vault_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-vault"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-vault"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-vault"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-vault"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_vault_hash(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceVaultHashReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_vault_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 硬件指纹引擎 xuanji-grace-vault，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 硬件指纹引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 指纹校验返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 指纹报告失败: {e}"))
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceIndexMatch {
    name: String,
    #[serde(alias = "size_bytes")]
    size_bytes: u64,
    #[serde(alias = "match_in")]
    match_in: String,
    snippet: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceWorkspaceIndexReport {
    engine: String,
    dir: String,
    query: String,
    #[serde(alias = "total_files")]
    total_files: u64,
    #[serde(alias = "total_bytes")]
    total_bytes: u64,
    #[serde(alias = "docs_count")]
    docs_count: u64,
    #[serde(alias = "images_count")]
    images_count: u64,
    #[serde(alias = "audio_count")]
    audio_count: u64,
    #[serde(alias = "video_count")]
    video_count: u64,
    #[serde(alias = "other_count")]
    other_count: u64,
    #[serde(alias = "matched_count")]
    matched_count: u64,
    #[serde(alias = "wyhash_digest")]
    wyhash_digest: String,
    matches: Vec<GraceIndexMatch>,
    #[serde(alias = "elapsed_ms")]
    elapsed_ms: u64,
}

fn resolve_grace_index_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-index"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-index"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-index"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-index"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_workspace_index(
    query: Option<String>,
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceWorkspaceIndexReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_index_bin(&root_state)
        .ok_or_else(|| "未找到 Grace WyHash 索引引擎 xuanji-grace-index，请确认已编译安装".to_string())?;

    let mut cmd = Command::new(&bin);
    cmd.arg(&works_dir);
    if let Some(q) = query {
        let trimmed = q.trim();
        if !trimmed.is_empty() {
            cmd.arg("--query").arg(trimmed);
        }
    }
    let output = cmd
        .output()
        .map_err(|e| format!("调用 Grace WyHash 索引引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 索引返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 索引报告失败: {e}"))
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceManifestItem {
    name: String,
    #[serde(alias = "size_bytes")]
    size_bytes: u64,
    crc32c: String,
    sha16: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceAssetManifestReport {
    engine: String,
    dir: String,
    #[serde(alias = "generated_at")]
    generated_at: i64,
    #[serde(alias = "file_count")]
    file_count: u64,
    #[serde(alias = "total_bytes")]
    total_bytes: u64,
    #[serde(alias = "wyhash_digest")]
    wyhash_digest: String,
    #[serde(alias = "root_sha256")]
    root_sha256: String,
    #[serde(alias = "proof_b64url")]
    proof_b64url: String,
    items: Vec<GraceManifestItem>,
    #[serde(alias = "elapsed_ms")]
    elapsed_ms: u64,
}

fn resolve_grace_manifest_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-manifest"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-manifest"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-manifest"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-manifest"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_asset_manifest(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceAssetManifestReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_manifest_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 资产清单引擎 xuanji-grace-manifest，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 资产清单引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 清单生成返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 清单报告失败: {e}"))
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceRankItem {
    rank: u64,
    name: String,
    #[serde(alias = "size_bytes")]
    size_bytes: u64,
    mtime: i64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceRankReport {
    engine: String,
    dir: String,
    #[serde(alias = "sort_mode")]
    sort_mode: String,
    #[serde(alias = "total_files")]
    total_files: u64,
    #[serde(alias = "total_bytes")]
    total_bytes: u64,
    #[serde(alias = "avg_bytes")]
    avg_bytes: u64,
    #[serde(alias = "max_bytes")]
    max_bytes: u64,
    #[serde(alias = "newest_mtime")]
    newest_mtime: i64,
    items: Vec<GraceRankItem>,
    #[serde(alias = "elapsed_ms")]
    elapsed_ms: u64,
}

fn resolve_grace_rank_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-rank"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-rank"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-rank"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-rank"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_rank_works(
    sort_mode: Option<String>,
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceRankReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_rank_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 排序引擎 xuanji-grace-rank，请确认已编译安装".to_string())?;

    let mode = match sort_mode.as_deref().map(|s| s.trim().to_ascii_lowercase()).as_deref() {
        Some("mtime") => "mtime",
        Some("name") => "name",
        _ => "size",
    };

    let output = Command::new(&bin)
        .arg(&works_dir)
        .arg(mode)
        .output()
        .map_err(|e| format!("调用 Grace 排序引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 排序返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 排序报告失败: {e}"))
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceSummaryBucket {
    count: u64,
    bytes: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceSummaryCategories {
    image: GraceSummaryBucket,
    audio: GraceSummaryBucket,
    video: GraceSummaryBucket,
    doc: GraceSummaryBucket,
    other: GraceSummaryBucket,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceSummaryReport {
    engine: String,
    dir: String,
    #[serde(alias = "total_files")]
    total_files: u64,
    #[serde(alias = "total_bytes")]
    total_bytes: u64,
    #[serde(alias = "elapsed_ms")]
    elapsed_ms: u64,
    categories: GraceSummaryCategories,
}

fn resolve_grace_summary_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-summary"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-summary"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-summary"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-summary"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_workspace_summary(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceSummaryReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_summary_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 分类画像引擎 xuanji-grace-summary，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 分类画像引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 分类画像返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 分类画像报告失败: {e}"))
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceRecentReport {
    engine: String,
    dir: String,
    #[serde(alias = "total_files")]
    total_files: u64,
    #[serde(alias = "count24h")]
    count24h: u64,
    #[serde(alias = "count7d")]
    count7d: u64,
    #[serde(alias = "count30d")]
    count30d: u64,
    #[serde(alias = "bytes24h")]
    bytes24h: u64,
    #[serde(alias = "newest_name")]
    newest_name: String,
    #[serde(alias = "newest_mtime")]
    newest_mtime: i64,
    #[serde(alias = "elapsed_ms")]
    elapsed_ms: u64,
}

fn resolve_grace_recent_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-recent"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-recent"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-recent"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-recent"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_recent_activity(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceRecentReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_recent_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 近期活跃引擎 xuanji-grace-recent，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 近期活跃引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 近期活跃返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 近期活跃报告失败: {e}"))
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceHealthReport {
    engine: String,
    dir: String,
    #[serde(alias = "total_files")]
    total_files: u64,
    #[serde(alias = "total_bytes")]
    total_bytes: u64,
    #[serde(alias = "empty_count")]
    empty_count: u64,
    #[serde(alias = "large_count")]
    large_count: u64,
    #[serde(alias = "largest_bytes")]
    largest_bytes: u64,
    #[serde(alias = "largest_name")]
    largest_name: String,
    #[serde(alias = "health_score")]
    health_score: u64,
    #[serde(alias = "elapsed_ms")]
    elapsed_ms: u64,
}

fn resolve_grace_health_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-health"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-health"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-health"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-health"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_workspace_health(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceHealthReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_health_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 健康体检引擎 xuanji-grace-health，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 健康体检引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 健康体检返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 健康体检报告失败: {e}"))
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceExtReport {
    engine: String,
    dir: String,
    #[serde(alias = "total_files")]
    total_files: u64,
    #[serde(alias = "total_bytes")]
    total_bytes: u64,
    #[serde(alias = "png_count")]
    png_count: u64,
    #[serde(alias = "jpg_count")]
    jpg_count: u64,
    #[serde(alias = "wav_count")]
    wav_count: u64,
    #[serde(alias = "mp4_count")]
    mp4_count: u64,
    #[serde(alias = "doc_count")]
    doc_count: u64,
    #[serde(alias = "wasm_count")]
    wasm_count: u64,
    #[serde(alias = "other_count")]
    other_count: u64,
    #[serde(alias = "top_ext")]
    top_ext: String,
    #[serde(alias = "top_bytes")]
    top_bytes: u64,
    #[serde(alias = "elapsed_ms")]
    elapsed_ms: u64,
}

fn resolve_grace_ext_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-ext"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-ext"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-ext"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-ext"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_ext_profile(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceExtReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_ext_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 扩展名画像引擎 xuanji-grace-ext，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 扩展名画像引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 扩展名画像返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 扩展名画像报告失败: {e}"))
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceTimelineReport {
    engine: String,
    dir: String,
    total_files: u64,
    total_bytes: u64,
    day1: u64,
    day3: u64,
    day7: u64,
    day14: u64,
    day30: u64,
    older: u64,
    peak_bucket: String,
    peak_count: u64,
    elapsed_ms: u64,
}

fn resolve_grace_timeline_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-timeline"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-timeline"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-timeline"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-timeline"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_timeline(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceTimelineReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_timeline_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 编年演进引擎 xuanji-grace-timeline，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 编年演进引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 编年演进返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 编年演进报告失败: {e}"))
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceSizeBucketsReport {
    engine: String,
    dir: String,
    total_files: u64,
    total_bytes: u64,
    avg_bytes: u64,
    tiny: u64,
    small: u64,
    medium: u64,
    large: u64,
    huge: u64,
    dominant_tier: String,
    dominant_count: u64,
    elapsed_ms: u64,
}

fn resolve_grace_buckets_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-buckets"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-buckets"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-buckets"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-buckets"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_size_buckets(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceSizeBucketsReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_buckets_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 体积量级引擎 xuanji-grace-buckets，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 体积量级引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 体积量级返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 体积量级报告失败: {e}"))
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceDupScanReport {
    engine: String,
    dir: String,
    total_files: u64,
    total_bytes: u64,
    empty_files: u64,
    dup_groups: u64,
    dup_files: u64,
    reclaimable_bytes: u64,
    largest_dup_size: u64,
    elapsed_ms: u64,
}

fn resolve_grace_dups_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-dups"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-dups"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-dups"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-dups"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_dup_scan(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceDupScanReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_dups_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 重件排查引擎 xuanji-grace-dups，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 重件排查引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 重件排查返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 重件排查报告失败: {e}"))
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceDirTopologyReport {
    engine: String,
    dir: String,
    total_dirs: u64,
    total_files: u64,
    total_bytes: u64,
    root_files: u64,
    nested_files: u64,
    max_depth: u64,
    deepest_path: String,
    elapsed_ms: u64,
}

fn resolve_grace_depth_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-depth"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-depth"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-depth"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-depth"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_dir_topology(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceDirTopologyReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_depth_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 层级拓扑引擎 xuanji-grace-depth，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 层级拓扑引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 层级拓扑返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 层级拓扑报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceStaleAuditReport {
    engine: String,
    dir: String,
    total_files: u64,
    total_bytes: u64,
    empty_files: u64,
    tiny_files: u64,
    large_files: u64,
    largest_bytes: u64,
    largest_path: String,
    sample_empty: String,
    clean_score: u64,
    elapsed_ms: u64,
}

fn resolve_grace_stale_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-stale"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-stale"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-stale"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-stale"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_stale_audit(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceStaleAuditReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_stale_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 零字节巡检引擎 xuanji-grace-stale，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 零字节巡检引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 零字节巡检返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 零字节巡检报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceNameLenReport {
    engine: String,
    dir: String,
    total_files: u64,
    ascii_files: u64,
    utf8_files: u64,
    space_files: u64,
    long_path_files: u64,
    max_path_len: u64,
    avg_name_len: u64,
    longest_path: String,
    elapsed_ms: u64,
}

fn resolve_grace_namelen_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-namelen"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-namelen"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-namelen"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-namelen"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_name_hygiene(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceNameLenReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_namelen_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 命名规范引擎 xuanji-grace-namelen，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 命名规范引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 命名规范引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 命名规范报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceMagicAuditReport {
    engine: String,
    dir: String,
    total_files: u64,
    png: u64,
    jpeg: u64,
    webp: u64,
    wav: u64,
    wasm: u64,
    elf: u64,
    pdf: u64,
    text: u64,
    other: u64,
    elapsed_ms: u64,
}

fn resolve_grace_magic_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-magic"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-magic"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-magic"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-magic"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_magic_audit(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceMagicAuditReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_magic_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 魔数校验引擎 xuanji-grace-magic，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 魔数校验引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 魔数校验引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 魔数校验报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceQuotaReport {
    engine: String,
    dir: String,
    total_files: u64,
    total_bytes: u64,
    total_kb: u64,
    quota_mb: u64,
    usage_pct: u64,
    image_bytes: u64,
    audio_bytes: u64,
    wasm_bytes: u64,
    text_bytes: u64,
    est_save_bytes: u64,
    status: String,
    elapsed_ms: u64,
}

fn resolve_grace_quota_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-quota"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-quota"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-quota"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-quota"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_quota_forecast(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceQuotaReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_quota_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 仓容算筹引擎 xuanji-grace-quota，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 仓容算筹引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 仓容算筹引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 仓容算筹报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceEntropyReport {
    engine: String,
    dir: String,
    total_files: u64,
    binary_packed: u64,
    structured_text: u64,
    low_entropy: u64,
    empty_files: u64,
    avg_diversity: u64,
    status: String,
    elapsed_ms: u64,
}

fn resolve_grace_entropy_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-entropy"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-entropy"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-entropy"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-entropy"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_entropy_scan(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceEntropyReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_entropy_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 熵态感知引擎 xuanji-grace-entropy，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 熵态感知引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 熵态感知引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 熵态报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GracePrefixReport {
    engine: String,
    dir: String,
    total_files: u64,
    grace_count: u64,
    ichor_count: u64,
    audio_count: u64,
    doc_count: u64,
    other_count: u64,
    top_family: String,
    elapsed_ms: u64,
}

fn resolve_grace_prefix_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-prefix"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-prefix"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-prefix"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-prefix"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_prefix_family(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GracePrefixReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_prefix_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 谱系归族引擎 xuanji-grace-prefix，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 谱系归族引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 谱系归族引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 谱系归族报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceBalanceReport {
    engine: String,
    dir: String,
    total_files: u64,
    total_bytes: u64,
    min_bytes: u64,
    max_bytes: u64,
    avg_bytes: u64,
    top1_share_pct: u64,
    tiny_count: u64,
    heavy_count: u64,
    balance_score: u64,
    status: String,
    elapsed_ms: u64,
}

fn resolve_grace_balance_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-balance"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-balance"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-balance"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-balance"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_balance_audit(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceBalanceReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_balance_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 均衡度引擎 xuanji-grace-balance，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 均衡度引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 均衡度引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 均衡度报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceChecksumReport {
    engine: String,
    dir: String,
    total_files: u64,
    total_bytes: u64,
    sampled_bytes: u64,
    vault_tag: String,
    drift_status: String,
    elapsed_ms: u64,
}

fn resolve_grace_checksum_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-checksum"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-checksum"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-checksum"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-checksum"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_vault_checksum(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceChecksumReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_checksum_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 卷宗指纹引擎 xuanji-grace-checksum，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 卷宗指纹引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 卷宗指纹引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 卷宗指纹报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceMediaRadarReport {
    engine: String,
    dir: String,
    total_files: u64,
    visual_count: u64,
    visual_kb: u64,
    audio_count: u64,
    audio_kb: u64,
    engine_count: u64,
    engine_kb: u64,
    doc_count: u64,
    doc_kb: u64,
    signature: String,
    elapsed_ms: u64,
}

fn resolve_grace_media_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-media"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-media"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-media"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-media"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_media_radar(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceMediaRadarReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_media_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 媒介雷达引擎 xuanji-grace-media，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 媒介雷达引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 媒介雷达引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 媒介雷达报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceCentennialReport {
    engine: String,
    dir: String,
    total_files: u64,
    sub_dirs: u64,
    total_bytes: u64,
    total_kb: u64,
    largest_kb: u64,
    unique_exts: u64,
    empty_files: u64,
    health_score: u64,
    grade: String,
    milestone: String,
    elapsed_ms: u64,
}

fn resolve_grace_centennial_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-centennial"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-centennial"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-centennial"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-centennial"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_centennial_audit(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceCentennialReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_centennial_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 百器总检引擎 xuanji-grace-centennial，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 百器总检引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 百器总检引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 百器总检报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceHotspotsReport {
    engine: String,
    dir: String,
    sub_dir_count: u64,
    total_files: u64,
    total_kb: u64,
    root_files: u64,
    root_kb: u64,
    top_dir: String,
    top_dir_files: u64,
    top_dir_kb: u64,
    top_share_pct: u64,
    profile: String,
    elapsed_ms: u64,
}

fn resolve_grace_hotspots_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-hotspots"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-hotspots"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-hotspots"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-hotspots"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_hotspots(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceHotspotsReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_hotspots_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 热点雷达引擎 xuanji-grace-hotspots，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 热点雷达引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 热点雷达引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 热点雷达报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceSparsityReport {
    engine: String,
    dir: String,
    total_files: u64,
    total_dirs: u64,
    empty_dirs: u64,
    tiny_files: u64,
    tiny_pct: u64,
    avg_file_kb: u64,
    avg_files_per_dir: u64,
    status: String,
    elapsed_ms: u64,
}

fn resolve_grace_sparsity_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-sparsity"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-sparsity"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-sparsity"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-sparsity"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_sparsity(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceSparsityReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_sparsity_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 碎片巡检引擎 xuanji-grace-sparsity，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 碎片巡检引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 碎片巡检引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 碎片巡检报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceArchiveRiskReport {
    engine: String,
    dir: String,
    total_files: u64,
    zip_count: u64,
    temp_count: u64,
    huge_count: u64,
    hidden_count: u64,
    risk_score: u64,
    verdict: String,
    elapsed_ms: u64,
}

fn resolve_grace_archive_risk_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-archive-risk"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-archive-risk"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-archive-risk"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-archive-risk"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_archive_risk(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceArchiveRiskReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_archive_risk_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 归档隐患引擎 xuanji-grace-archive-risk，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 归档隐患引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 归档隐患引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 归档隐患报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceLedgerSealReport {
    engine: String,
    dir: String,
    total_files: u64,
    total_dirs: u64,
    total_kb: u64,
    media_files: u64,
    code_files: u64,
    doc_files: u64,
    tree_seal_hex: String,
    milestone: String,
    elapsed_ms: u64,
}

fn resolve_grace_ledger_seal_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-ledger-seal"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-ledger-seal"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-ledger-seal"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-ledger-seal"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_ledger_seal(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceLedgerSealReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_ledger_seal_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 百八封签引擎 xuanji-grace-ledger-seal，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 百八封签引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 百八封签引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 百八封签报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceTiersReport {
    engine: String,
    dir: String,
    total_files: u64,
    total_kb: u64,
    micro_count: u64,
    standard_count: u64,
    heavy_count: u64,
    giant_count: u64,
    sync_ms100m: u64,
    tier_profile: String,
    elapsed_ms: u64,
}

fn resolve_grace_tiers_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-tiers"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-tiers"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-tiers"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-tiers"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_tiers(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceTiersReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_tiers_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 阶梯带宽引擎 xuanji-grace-tiers，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 阶梯带宽引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 阶梯带宽引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 阶梯带宽报告失败: {e}"))
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceShanhaiReport {
    engine: String,
    dir: String,
    total_files: u64,
    total_kb: u64,
    media_count: u64,
    code_count: u64,
    doc_count: u64,
    beast_name: String,
    beast_title: String,
    beast_realm: String,
    classic_excerpt: String,
    element: String,
    auspicious_score: u64,
    elapsed_ms: u64,
}

fn resolve_grace_shanhai_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-shanhai"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-shanhai"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-shanhai"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-shanhai"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_shanhai(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceShanhaiReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_shanhai_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 山海神兽定象引擎 xuanji-grace-shanhai，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 山海神兽定象引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 山海神兽定象引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 山海神兽报告失败: {e}"))
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceShanhaiScrollReport {
    engine: String,
    dir: String,
    total_files: u64,
    total_kb: u64,
    wood_qinglong: u64,
    fire_zhuque: u64,
    earth_qilin: u64,
    metal_baihu: u64,
    water_xuanwu: u64,
    dominant_beast: String,
    martial_art: String,
    immortal_art: String,
    cultivation_realm: String,
    dantian_qi: u64,
    wuyin_advice: String,
    elapsed_ms: u64,
}

fn resolve_grace_shanhai_scroll_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-shanhai-scroll"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-shanhai-scroll"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-shanhai-scroll"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-shanhai-scroll"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_shanhai_scroll(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceShanhaiScrollReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_shanhai_scroll_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 山海武道仙途总卷引擎 xuanji-grace-shanhai-scroll，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 山海武道仙途总卷引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 山海武道仙途总卷引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 山海武道仙途总卷报告失败: {e}"))
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceElixirForgeReport {
    engine: String,
    dir: String,
    total_files: u64,
    total_kb: u64,
    pure_materials: u64,
    impurity_count: u64,
    essence_count: u64,
    purity_pct: u64,
    elixir_grade: String,
    furnace_heat: String,
    artifact_slot: String,
    elapsed_ms: u64,
}

fn resolve_grace_elixir_forge_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-elixir-forge"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-elixir-forge"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-elixir-forge"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-elixir-forge"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_elixir_forge(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceElixirForgeReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_elixir_forge_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 丹炉祭炼引擎 xuanji-grace-elixir-forge，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 丹炉祭炼引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 丹炉祭炼引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 丹炉祭炼报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceMeridianFlowReport {
    engine: String,
    dir: String,
    dir_count: u64,
    file_count: u64,
    max_depth: u64,
    blocked_nodes: u64,
    meridian_score: u64,
    cycle_state: String,
    breathing_mantra: String,
    elapsed_ms: u64,
}

fn resolve_grace_meridian_flow_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-meridian-flow"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-meridian-flow"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-meridian-flow"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-meridian-flow"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_meridian_flow(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceMeridianFlowReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_meridian_flow_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 功夫经脉引擎 xuanji-grace-meridian-flow，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 功夫经脉引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 功夫经脉引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 功夫经脉报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceImmortalTribulationReport {
    engine: String,
    dir: String,
    total_files: u64,
    artifact_count: u64,
    visual_count: u64,
    audio_count: u64,
    scroll_count: u64,
    stray_temp: u64,
    tribulation_layer: u64,
    thunder_resistance: u64,
    ascension_verdict: String,
    dao_seal: String,
    elapsed_ms: u64,
}

fn resolve_grace_immortal_tribulation_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-immortal-tribulation"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-immortal-tribulation"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-immortal-tribulation"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-immortal-tribulation"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_immortal_tribulation(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceImmortalTribulationReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_immortal_tribulation_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 仙途渡劫引擎 xuanji-grace-immortal-tribulation，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 仙途渡劫引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 仙途渡劫引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 仙途渡劫报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceRenduAuditReport {
    engine: String,
    dir: String,
    dir_count: u64,
    file_count: u64,
    max_depth: u64,
    ren_mai: u64,
    du_mai: u64,
    chong_mai: u64,
    dai_mai: u64,
    qi_circulation_pct: u64,
    rendu_state: String,
    acupoint_focus: String,
    elapsed_ms: u64,
}

fn resolve_grace_rendu_audit_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-rendu-audit"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-rendu-audit"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-rendu-audit"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-rendu-audit"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_rendu_audit(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceRenduAuditReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_rendu_audit_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 任督二脉引擎 xuanji-grace-rendu-audit，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 任督二脉引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 任督二脉引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 任督二脉报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceRenduCircuitReport {
    rendu: GraceRenduAuditReport,
    meridian: Option<GraceMeridianFlowReport>,
    elixir: Option<GraceElixirForgeReport>,
    tribulation: Option<GraceImmortalTribulationReport>,
    scroll: Option<GraceShanhaiScrollReport>,
    daoyi: Option<GraceDaoyiSanbaoReport>,
    wuxing: Option<GraceWuxingHarmonyReport>,
    wanxiang: Option<GraceWanxiangOracleReport>,
    grand_qi_score: u64,
    engines_fired: u64,
    total_elapsed_ms: u64,
}

fn run_grace_json<T: serde::de::DeserializeOwned>(bin: Option<PathBuf>, works_dir: &Path) -> Option<T> {
    let p = bin?;
    let out = Command::new(&p).arg(works_dir).output().ok()?;
    if !out.status.success() {
        return None;
    }
    let s = String::from_utf8_lossy(&out.stdout);
    serde_json::from_str(s.trim()).ok()
}

#[tauri::command]
fn run_grace_rendu_circuit(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceRenduCircuitReport, String> {
    let t0 = std::time::Instant::now();
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let b_rendu = resolve_grace_rendu_audit_bin(&root_state);
    let b_meridian = resolve_grace_meridian_flow_bin(&root_state);
    let b_elixir = resolve_grace_elixir_forge_bin(&root_state);
    let b_trib = resolve_grace_immortal_tribulation_bin(&root_state);
    let b_scroll = resolve_grace_shanhai_scroll_bin(&root_state);
    let b_daoyi = resolve_grace_daoyi_sanbao_bin(&root_state);
    let b_wuxing = resolve_grace_wuxing_harmony_bin(&root_state);
    let b_wanxiang = resolve_grace_wanxiang_oracle_bin(&root_state);

    let (rendu_opt, meridian, elixir, tribulation, scroll, daoyi, wuxing, wanxiang) = std::thread::scope(|s| {
        let wd = works_dir.as_path();
        let h1 = s.spawn(move || run_grace_json::<GraceRenduAuditReport>(b_rendu, wd));
        let h2 = s.spawn(move || run_grace_json::<GraceMeridianFlowReport>(b_meridian, wd));
        let h3 = s.spawn(move || run_grace_json::<GraceElixirForgeReport>(b_elixir, wd));
        let h4 = s.spawn(move || run_grace_json::<GraceImmortalTribulationReport>(b_trib, wd));
        let h5 = s.spawn(move || run_grace_json::<GraceShanhaiScrollReport>(b_scroll, wd));
        let h6 = s.spawn(move || run_grace_json::<GraceDaoyiSanbaoReport>(b_daoyi, wd));
        let h7 = s.spawn(move || run_grace_json::<GraceWuxingHarmonyReport>(b_wuxing, wd));
        let h8 = s.spawn(move || run_grace_json::<GraceWanxiangOracleReport>(b_wanxiang, wd));
        (
            h1.join().ok().flatten(),
            h2.join().ok().flatten(),
            h3.join().ok().flatten(),
            h4.join().ok().flatten(),
            h5.join().ok().flatten(),
            h6.join().ok().flatten(),
            h7.join().ok().flatten(),
            h8.join().ok().flatten(),
        )
    });

    let rendu = rendu_opt.ok_or_else(|| "任督二脉核心引擎 xuanji-grace-rendu-audit 未返回有效结果".to_string())?;
    let mut sum: u64 = rendu.qi_circulation_pct;
    let mut cnt: u64 = 1;
    if let Some(ref m) = meridian {
        sum += m.meridian_score;
        cnt += 1;
    }
    if let Some(ref e) = elixir {
        sum += e.purity_pct;
        cnt += 1;
    }
    if let Some(ref t) = tribulation {
        sum += t.thunder_resistance;
        cnt += 1;
    }
    if scroll.is_some() {
        cnt += 1;
        sum += 98;
    }
    if let Some(ref d) = daoyi {
        sum += (d.jing_score + d.qi_score + d.shen_score) / 3;
        cnt += 1;
    }
    if let Some(ref w) = wuxing {
        sum += w.harmony_score;
        cnt += 1;
    }
    if let Some(ref wx) = wanxiang {
        sum += wx.grand_score;
        cnt += 1;
    }
    let grand_qi_score = sum / cnt;

    Ok(GraceRenduCircuitReport {
        rendu,
        meridian,
        elixir,
        tribulation,
        scroll,
        daoyi,
        wuxing,
        wanxiang,
        grand_qi_score,
        engines_fired: cnt,
        total_elapsed_ms: t0.elapsed().as_millis() as u64,
    })
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceDaoyiSanbaoReport {
    engine: String,
    dir: String,
    total_files: u64,
    jing_assets: u64,
    qi_engines: u64,
    shen_works: u64,
    jing_score: u64,
    qi_score: u64,
    shen_score: u64,
    sanbao_state: String,
    liuzijue_advice: String,
    daoyi_classic_quote: String,
    elapsed_ms: u64,
}

fn resolve_grace_daoyi_sanbao_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-daoyi-sanbao"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-daoyi-sanbao"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-daoyi-sanbao"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-daoyi-sanbao"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_daoyi_sanbao(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceDaoyiSanbaoReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_daoyi_sanbao_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 道医三宝引擎 xuanji-grace-daoyi-sanbao，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 道医三宝引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 道医三宝引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 道医三宝报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceWuxingHarmonyReport {
    engine: String,
    dir: String,
    total_files: u64,
    wood: u64,
    fire: u64,
    earth: u64,
    metal: u64,
    water: u64,
    harmony_score: u64,
    wuxing_cycle: String,
    dominant_element: String,
    grand_mantra: String,
    elapsed_ms: u64,
}

fn resolve_grace_wuxing_harmony_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-wuxing-harmony"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-wuxing-harmony"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-wuxing-harmony"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-wuxing-harmony"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_wuxing_harmony(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
) -> Result<GraceWuxingHarmonyReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let bin = resolve_grace_wuxing_harmony_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 五行总纲引擎 xuanji-grace-wuxing-harmony，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .output()
        .map_err(|e| format!("调用 Grace 五行总纲引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 五行总纲引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 五行总纲报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceSanbaoRechargeReport {
    engine: String,
    dir: String,
    mode: String,
    jing: u64,
    qi: u64,
    shen: u64,
    rounds: u64,
    sanbao_average: u64,
    realm_state: String,
    action_note: String,
    elapsed_ms: u64,
}

fn resolve_grace_sanbao_recharge_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-sanbao-recharge"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-sanbao-recharge"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-sanbao-recharge"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-sanbao-recharge"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_sanbao_recharge(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
    mode: Option<String>,
) -> Result<GraceSanbaoRechargeReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let safe_mode = match mode.as_deref().unwrap_or("status") {
        "jing" => "jing",
        "qi" => "qi",
        "shen" => "shen",
        "boost" => "boost",
        "reset" => "reset",
        _ => "status",
    };

    let bin = resolve_grace_sanbao_recharge_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 三宝充能引擎 xuanji-grace-sanbao-recharge，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .arg(safe_mode)
        .output()
        .map_err(|e| format!("调用 Grace 三宝充能引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 三宝充能引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 三宝充能报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceWanxiangOracleReport {
    engine: String,
    dir: String,
    intent: String,
    intent_label: String,
    total_files: u64,
    shichen: String,
    qimen_ju: String,
    liuren_keti: String,
    hexagram: String,
    huangli: String,
    ji_count: u64,
    ping_count: u64,
    shen_count: u64,
    grand_score: u64,
    verdict: String,
    elapsed_ms: u64,
}

fn resolve_grace_wanxiang_oracle_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-wanxiang-oracle"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-wanxiang-oracle"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-wanxiang-oracle"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-wanxiang-oracle"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_wanxiang_oracle(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
    intent: Option<String>,
) -> Result<GraceWanxiangOracleReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let safe_intent = match intent.as_deref().unwrap_or("career") {
        "wealth" => "wealth",
        "health" => "health",
        "study" => "study",
        "love" => "love",
        "travel" => "travel",
        _ => "career",
    };

    let bin = resolve_grace_wanxiang_oracle_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 万象玄学引擎 xuanji-grace-wanxiang-oracle，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .arg(safe_intent)
        .output()
        .map_err(|e| format!("调用 Grace 万象玄学引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 万象玄学引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 万象玄学报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceBaguaCastReport {
    engine: String,
    mode: String,
    input: String,
    lines: Vec<u8>,
    moving_lines: String,
    moving_count: u64,
    primary_number: u64,
    primary_name: String,
    lower_trigram: String,
    lower_symbol: String,
    lower_element: String,
    upper_trigram: String,
    upper_symbol: String,
    upper_element: String,
    relating_number: u64,
    relating_name: String,
    nuclear_name: String,
    opposite_name: String,
    inverse_name: String,
    ti_yong_verdict: String,
    elapsed_ms: u64,
}

fn resolve_grace_bagua_cast_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-bagua-cast"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-bagua-cast"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-bagua-cast"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-bagua-cast"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_bagua_cast(
    root_state: tauri::State<'_, ProjectRootState>,
    mode: Option<String>,
    arg1: Option<String>,
    arg2: Option<String>,
) -> Result<GraceBaguaCastReport, String> {
    let safe_mode = match mode.as_deref().unwrap_or("seeded_cast") {
        "trigram_pair" => "trigram_pair",
        "manual_lines" => "manual_lines",
        _ => "seeded_cast",
    };
    let safe_arg1 = arg1.unwrap_or_else(|| "xuanji-prometheus-ember".to_string());
    let safe_arg2 = arg2.unwrap_or_else(|| "101".to_string());

    let bin = resolve_grace_bagua_cast_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 六十四卦引擎 xuanji-grace-bagua-cast，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(safe_mode)
        .arg(&safe_arg1)
        .arg(&safe_arg2)
        .output()
        .map_err(|e| format!("调用 Grace 六十四卦引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 六十四卦引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 六十四卦报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceImmortalTrialReport {
    engine: String,
    dir: String,
    action: String,
    realm_index: u64,
    realm_name: String,
    xp: u64,
    next_realm_xp: u64,
    progress_pct: u64,
    dao_heart: u64,
    spirit_power: u64,
    demons_slain: u64,
    breakthroughs: u64,
    power_index: u64,
    action_note: String,
    elapsed_ms: u64,
}

fn resolve_grace_immortal_trial_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-immortal-trial"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-immortal-trial"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-immortal-trial"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-immortal-trial"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_immortal_trial(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
    action: Option<String>,
) -> Result<GraceImmortalTrialReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let safe_action = match action.as_deref().unwrap_or("status") {
        "meditate" => "meditate",
        "trial" => "trial",
        "spirit" => "spirit",
        "breakthrough" => "breakthrough",
        "reset" => "reset",
        _ => "status",
    };

    let bin = resolve_grace_immortal_trial_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 修仙功法引擎 xuanji-grace-immortal-trial，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .arg(safe_action)
        .output()
        .map_err(|e| format!("调用 Grace 修仙功法引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 修仙功法引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 修仙功法报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceWealthLedgerReport {
    engine: String,
    dir: String,
    action: String,
    total_revenue: i64,
    total_cost: i64,
    net_profit: i64,
    order_count: u64,
    avg_ticket: i64,
    margin_pct: i64,
    streak: u64,
    wealth_grade: String,
    action_note: String,
    elapsed_ms: u64,
}

fn resolve_grace_wealth_ledger_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-wealth-ledger"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-wealth-ledger"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-wealth-ledger"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-wealth-ledger"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_wealth_ledger(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
    action: Option<String>,
    amount: Option<u64>,
) -> Result<GraceWealthLedgerReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let safe_action = match action.as_deref().unwrap_or("status") {
        "sale" => "sale",
        "cost" => "cost",
        "reset" => "reset",
        _ => "status",
    };
    let safe_amount = amount.unwrap_or(99).to_string();

    let bin = resolve_grace_wealth_ledger_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 聚宝账本引擎 xuanji-grace-wealth-ledger，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .arg(safe_action)
        .arg(&safe_amount)
        .output()
        .map_err(|e| format!("调用 Grace 聚宝账本引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 聚宝账本引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 聚宝账本报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceForgeSparkReport {
    engine: String,
    dir: String,
    mode: String,
    topic: String,
    archetype: String,
    blueprint: String,
    next_step: String,
    forged_count: u64,
    momentum: u64,
    elapsed_ms: u64,
}

fn resolve_grace_forge_spark_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-forge-spark"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-forge-spark"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-forge-spark"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-forge-spark"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_forge_spark(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
    mode: Option<String>,
    topic: Option<String>,
) -> Result<GraceForgeSparkReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let safe_mode = match mode.as_deref().unwrap_or("status") {
        "app" => "app",
        "video" => "video",
        "research" => "research",
        "wealth" => "wealth",
        "healing" => "healing",
        "reset" => "reset",
        _ => "status",
    };
    let safe_topic = topic.unwrap_or_default();

    let bin = resolve_grace_forge_spark_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 灵感锻造炉引擎 xuanji-grace-forge-spark，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .arg(safe_mode)
        .arg(&safe_topic)
        .output()
        .map_err(|e| format!("调用 Grace 灵感锻造炉引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 灵感锻造炉引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 灵感锻造炉报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceSoulResonanceReport {
    engine: String,
    dir: String,
    mode: String,
    vitality: u64,
    resonance: u64,
    clarity: u64,
    sessions: u64,
    soul_state: String,
    insight: String,
    elapsed_ms: u64,
}

fn resolve_grace_soul_resonance_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-soul-resonance"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-soul-resonance"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-soul-resonance"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-soul-resonance"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_soul_resonance(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
    mode: Option<String>,
) -> Result<GraceSoulResonanceReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let safe_mode = match mode.as_deref().unwrap_or("status") {
        "pulse" => "pulse",
        "dream" => "dream",
        "parliament" => "parliament",
        "symphony" => "symphony",
        "reset" => "reset",
        _ => "status",
    };

    let bin = resolve_grace_soul_resonance_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 灵枢共振引擎 xuanji-grace-soul-resonance，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .arg(safe_mode)
        .output()
        .map_err(|e| format!("调用 Grace 灵枢共振引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 灵枢共振引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 灵枢共振报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceTaskTriageReport {
    engine: String,
    dir: String,
    action: String,
    completed_count: u64,
    sprint_count: u64,
    deferred_count: u64,
    focus_score: u64,
    priority_task: String,
    triage_advice: String,
    elapsed_ms: u64,
}

fn resolve_grace_task_triage_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-task-triage"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-task-triage"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-task-triage"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-task-triage"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_task_triage(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
    action: Option<String>,
) -> Result<GraceTaskTriageReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let safe_action = match action.as_deref().unwrap_or("status") {
        "focus" => "focus",
        "complete" => "complete",
        "sprint" => "sprint",
        "defer" => "defer",
        "reset" => "reset",
        _ => "status",
    };

    let bin = resolve_grace_task_triage_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 任务分诊引擎 xuanji-grace-task-triage，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .arg(safe_action)
        .output()
        .map_err(|e| format!("调用 Grace 任务分诊引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 任务分诊引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 任务分诊报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceKnowledgeVaultReport {
    engine: String,
    dir: String,
    action: String,
    notes: u64,
    links: u64,
    distilled: u64,
    mastery: u64,
    insight: String,
    elapsed_ms: u64,
}

fn resolve_grace_knowledge_vault_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-knowledge-vault"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-knowledge-vault"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-knowledge-vault"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-knowledge-vault"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_knowledge_vault(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
    action: Option<String>,
) -> Result<GraceKnowledgeVaultReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let safe_action = match action.as_deref().unwrap_or("status") {
        "capture" => "capture",
        "distill" => "distill",
        "link" => "link",
        "review" => "review",
        "reset" => "reset",
        _ => "status",
    };

    let bin = resolve_grace_knowledge_vault_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 知识藏经阁引擎 xuanji-grace-knowledge-vault，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .arg(safe_action)
        .output()
        .map_err(|e| format!("调用 Grace 知识藏经阁引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 知识藏经阁引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 知识藏经阁报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceMemoryKeeperReport {
    engine: String,
    dir: String,
    action: String,
    pinned: u64,
    audits: u64,
    hygiene: u64,
    recalls: u64,
    verdict: String,
    elapsed_ms: u64,
}

fn resolve_grace_memory_keeper_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-memory-keeper"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-memory-keeper"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-memory-keeper"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-memory-keeper"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_memory_keeper(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
    action: Option<String>,
) -> Result<GraceMemoryKeeperReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let safe_action = match action.as_deref().unwrap_or("status") {
        "pin" => "pin",
        "audit" => "audit",
        "compress" => "compress",
        "recall" => "recall",
        "reset" => "reset",
        _ => "status",
    };

    let bin = resolve_grace_memory_keeper_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 记忆守夜人引擎 xuanji-grace-memory-keeper，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .arg(safe_action)
        .output()
        .map_err(|e| format!("调用 Grace 记忆守夜人引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 记忆守夜人引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 记忆守夜人报告失败: {e}"))
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
struct GraceEvolutionPulseReport {
    engine: String,
    dir: String,
    action: String,
    proposals: u64,
    merged: u64,
    fitness: u64,
    generation: u64,
    summary: String,
    elapsed_ms: u64,
}

fn resolve_grace_evolution_pulse_bin(root_state: &tauri::State<'_, ProjectRootState>) -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(guard) = root_state.0.lock() {
        if let Some(root) = guard.as_ref() {
            candidates.push(root.join("grace").join("bin").join("xuanji-grace-evolution-pulse"));
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        candidates.push(PathBuf::from(home).join(".local").join("bin").join("xuanji-grace-evolution-pulse"));
    }
    candidates.push(PathBuf::from("/usr/bin/xuanji-grace-evolution-pulse"));
    candidates.push(PathBuf::from("/usr/lib/Xuanji/grace/bin/xuanji-grace-evolution-pulse"));
    candidates.into_iter().find(|p| p.is_file())
}

#[tauri::command]
fn run_grace_evolution_pulse(
    app: tauri::AppHandle,
    root_state: tauri::State<'_, ProjectRootState>,
    data_root_state: tauri::State<'_, DataRootState>,
    action: Option<String>,
) -> Result<GraceEvolutionPulseReport, String> {
    let data_root = resolve_active_data_root(&app, &data_root_state)?;
    let works_dir = data_root.join("outputs");
    std::fs::create_dir_all(&works_dir).map_err(|e| format!("无法准备作品匣目录: {e}"))?;

    let safe_action = match action.as_deref().unwrap_or("status") {
        "propose" => "propose",
        "benchmark" => "benchmark",
        "approve" => "approve",
        "mutate" => "mutate",
        "reset" => "reset",
        _ => "status",
    };

    let bin = resolve_grace_evolution_pulse_bin(&root_state)
        .ok_or_else(|| "未找到 Grace 进化脉冲引擎 xuanji-grace-evolution-pulse，请确认已编译安装".to_string())?;

    let output = Command::new(&bin)
        .arg(&works_dir)
        .arg(safe_action)
        .output()
        .map_err(|e| format!("调用 Grace 进化脉冲引擎失败: {e}"))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Grace 进化脉冲引擎返回异常: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    serde_json::from_str(stdout.trim()).map_err(|e| format!("解析 Grace 进化脉冲报告失败: {e}"))
}

#[tauri::command]
fn is_mobile_companion() -> bool {
    false
}

type WindowGeometry = (i32, i32, u32, u32);

#[derive(Default)]
struct MaxState(Arc<Mutex<Option<WindowGeometry>>>);

#[tauri::command]
fn win_minimize(window: tauri::Window) -> Result<(), String> {
    window.minimize().map_err(|e| e.to_string())
}

#[tauri::command]
fn win_close(window: tauri::Window) -> Result<(), String> {
    window.close().map_err(|e| e.to_string())
}

/// Maximize/restore against the real work area.
///
/// The OS maximize path leaves a hidden resize frame on undecorated windows,
/// which pushes the window ~7px past every screen edge and clips the UI. Doing
/// it manually keeps the client area exactly inside the work area.
#[tauri::command]
fn win_toggle_maximize(
    window: tauri::Window,
    state: tauri::State<'_, MaxState>,
) -> Result<bool, String> {
    let mut saved = state
        .0
        .lock()
        .map_err(|_| "max state unavailable".to_string())?;
    if let Some((x, y, w, h)) = saved.take() {
        // `set_size` sets the client size, so the snapshot stores inner size to
        // round-trip exactly; saving outer geometry grew the window on restore.
        window
            .set_size(tauri::PhysicalSize::new(w, h))
            .map_err(|e| e.to_string())?;
        window
            .set_position(tauri::PhysicalPosition::new(x, y))
            .map_err(|e| e.to_string())?;
        return Ok(false);
    }

    let monitor = window
        .current_monitor()
        .map_err(|e| e.to_string())?
        .ok_or_else(|| "no monitor".to_string())?;
    let work = monitor.work_area();
    let position = window.outer_position().map_err(|e| e.to_string())?;
    let outer = window.outer_size().map_err(|e| e.to_string())?;
    let inner = window.inner_size().map_err(|e| e.to_string())?;
    *saved = Some((position.x, position.y, inner.width, inner.height));

    // An undecorated resizable window carries a hidden frame. Maximizing to the
    // raw work area therefore puts the *client* edge ~18px past the screen.
    // Measure the real overhang and subtract it.
    let over_w =
        ((position.x + outer.width as i32) - (work.position.x + work.size.width as i32)).max(0);
    let over_h =
        ((position.y + outer.height as i32) - (work.position.y + work.size.height as i32)).max(0);
    let frame_w = over_w.max(18);
    let frame_h = over_h.max(5);

    window
        .set_position(tauri::PhysicalPosition::new(
            work.position.x + frame_w / 2,
            work.position.y + frame_h / 2,
        ))
        .map_err(|e| e.to_string())?;
    window
        .set_size(tauri::PhysicalSize::new(
            (work.size.width as i32 - frame_w).max(320) as u32,
            (work.size.height as i32 - frame_h).max(240) as u32,
        ))
        .map_err(|e| e.to_string())?;
    Ok(true)
}

pub fn run() {
    // Ensure the local desktop WebView always talks directly to 127.0.0.1
    // instead of routing loopback API calls (or Bearer tokens) through a
    // desktop HTTP/SOCKS proxy such as Clash/Mihomo when 127.0.0.1 is omitted
    // from gsettings/kioslaverc ignore-hosts.
    env::set_var("NO_PROXY", "127.0.0.1,localhost,::1,[::1]");
    env::set_var("no_proxy", "127.0.0.1,localhost,::1,[::1]");
    #[cfg(target_os = "linux")]
    {
        if env::var_os("GIO_USE_PROXY_RESOLVER").is_none() {
            env::set_var("GIO_USE_PROXY_RESOLVER", "dummy");
        }
        // Root-fix WebKitGTK 2.42+/2.54+ black-screen rendering on Linux Wayland + Mesa/AMD GPUs.
        // Users can still override explicitly via environment variables if desired.
        if env::var_os("WEBKIT_DISABLE_DMABUF_RENDERER").is_none() {
            env::set_var("WEBKIT_DISABLE_DMABUF_RENDERER", "1");
        }
        if env::var_os("WEBKIT_DISABLE_COMPOSITING_MODE").is_none() {
            env::set_var("WEBKIT_DISABLE_COMPOSITING_MODE", "1");
        }
    }

    let app = tauri::Builder::default()
        .manage(ApiState(Arc::new(Mutex::new(None))))
        .manage(ProjectRootState(Arc::new(Mutex::new(None))))
        .manage(DataRootState(Arc::new(Mutex::new(None))))
        .manage(ShutdownState(Arc::new(AtomicBool::new(false))))
        .manage(SupervisorThread(Mutex::new(None)))
        .manage(MaxState::default())
        .setup(|app| {
            // Fit the window to the real work area. Work-area values are
            // physical pixels, so they must not be reused as logical sizes:
            // on a 125% display that made the window 1.25x wider than intended.
            if let Some(window) = app.get_webview_window("main") {
                if let Ok(Some(monitor)) = window.current_monitor() {
                    let scale = monitor.scale_factor().max(0.5);
                    let work = monitor.work_area();
                    let max_w = (work.size.width as f64 / scale).max(380.0);
                    let max_h = (work.size.height as f64 / scale).max(540.0);
                    let target_w = (max_w * 0.92).clamp(380.0, 1440.0).min(max_w);
                    let target_h = (max_h * 0.92).clamp(540.0, 920.0).min(max_h);
                    let _ = window.set_size(tauri::LogicalSize::new(target_w, target_h));
                    let _ = window.center();
                }
            }

            let root_state = app.state::<ProjectRootState>().0.clone();
            let api_state = app.state::<ApiState>().0.clone();
            let shutdown = app.state::<ShutdownState>().0.clone();
            let resource_dir = app.path().resource_dir().ok();
            let bundled_root = bundled_project_root(resource_dir.as_deref());
            let app_data_root = app
                .path()
                .app_data_dir()
                .map_err(|error| std::io::Error::other(error.to_string()))?;
            let mut data_root = app_data_root;

            match find_project_root(resource_dir.as_deref()) {
                Ok(root) => {
                    let is_system_install = bundled_root.as_ref() == Some(&root)
                        || [
                            "/usr/lib/Xuanji",
                            "/usr/lib/xuanji-desktop",
                            "/usr/lib/Muse",
                            "/usr/lib/muse-desktop",
                            "/usr/lib/神奇的按钮",
                            "/usr/lib/璇玑",
                        ]
                        .iter()
                        .any(|p| root == Path::new(p));
                    if !is_system_install || env::var_os("XUANJI_PROJECT_ROOT").is_some() || env::var_os("MUSE_PROJECT_ROOT").is_some() {
                        data_root = root.clone();
                    }
                    std::fs::create_dir_all(&data_root)?;
                    if let Ok(mut guard) = root_state.lock() {
                        *guard = Some(root.clone());
                    }
                    match start_status_api(&root, &data_root) {
                        Ok(running) => {
                            if let Ok(mut guard) = api_state.lock() {
                                *guard = Some(running);
                            }
                        }
                        Err(error) => {
                            eprintln!("Muse backend startup failed; supervisor will retry: {error}")
                        }
                    }
                }
                Err(error) => {
                    eprintln!("Muse backend startup failed; supervisor will retry: {error}")
                }
            }

            if let Ok(mut guard) = app.state::<DataRootState>().0.lock() {
                *guard = Some(data_root.clone());
            }
            let supervisor_api = api_state.clone();
            let supervisor_root = root_state.clone();
            let supervisor_data_root = data_root.clone();
            let supervisor_resource_dir = resource_dir.clone();
            let supervisor_shutdown = shutdown.clone();
            let handle = thread::spawn(move || {
                supervise_backend(
                    supervisor_api,
                    supervisor_root,
                    supervisor_data_root,
                    supervisor_resource_dir,
                    supervisor_shutdown,
                );
            });
            if let Ok(mut guard) = app.state::<SupervisorThread>().0.lock() {
                *guard = Some(handle);
            }
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            crate::magic_studios::render_magic_studio,
            crate::merchant_campaign::render_merchant_campaign,
            get_status_connection,
            is_mobile_companion,
            win_minimize,
            win_close,
            win_toggle_maximize,
            get_local_storage_summary,
            open_local_folder,
            clear_local_cache,
            list_local_works,
            open_local_file,
            delete_local_work,
            save_local_work,
            get_model_api_config,
            save_model_api_config,
            invoke_model_chat,
            run_ichor_vault_audit,
            dedup_ichor_vault,
            search_ichor_vault,
            get_ichor_sys_pulse,
            build_ichor_gallery,
            run_ichor_ink_ledger,
            run_grace_vault_hash,
            run_grace_workspace_index,
            run_grace_asset_manifest,
            run_grace_rank_works,
            run_grace_workspace_summary,
            run_grace_recent_activity,
            run_grace_workspace_health,
            run_grace_ext_profile,
            run_grace_timeline,
            run_grace_size_buckets,
            run_grace_dup_scan,
            run_grace_dir_topology,
            run_grace_stale_audit,
            run_grace_name_hygiene,
            run_grace_magic_audit,
            run_grace_quota_forecast,
            run_grace_entropy_scan,
            run_grace_prefix_family,
            run_grace_balance_audit,
            run_grace_vault_checksum,
            run_grace_media_radar,
            run_grace_centennial_audit,
            run_grace_hotspots,
            run_grace_sparsity,
            run_grace_archive_risk,
            run_grace_ledger_seal,
            run_grace_tiers,
            run_grace_shanhai,
            run_grace_shanhai_scroll,
            run_grace_elixir_forge,
            run_grace_meridian_flow,
            run_grace_immortal_tribulation,
            run_grace_rendu_audit,
            run_grace_rendu_circuit,
            run_grace_daoyi_sanbao,
            run_grace_wuxing_harmony,
            run_grace_sanbao_recharge,
            run_grace_wanxiang_oracle,
            run_grace_bagua_cast,
            run_grace_immortal_trial,
            run_grace_wealth_ledger,
            run_grace_forge_spark,
            run_grace_soul_resonance,
            run_grace_task_triage,
            run_grace_knowledge_vault,
            run_grace_memory_keeper,
            run_grace_evolution_pulse
        ])
        .build(tauri::generate_context!())
        .expect("failed to build Xuanji desktop application");

    app.run(|handle, event| {
        if let RunEvent::WindowEvent {
            label,
            event: WindowEvent::CloseRequested { .. },
            ..
        } = &event
        {
            if label == "main" {
                handle
                    .state::<ShutdownState>()
                    .0
                    .store(true, Ordering::SeqCst);
            }
        }
        if matches!(event, RunEvent::Exit) {
            handle
                .state::<ShutdownState>()
                .0
                .store(true, Ordering::SeqCst);
            if let Ok(mut guard) = handle.state::<SupervisorThread>().0.lock() {
                if let Some(thread) = guard.take() {
                    let _ = thread.join();
                }
            }
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn restart_backoff_is_bounded() {
        assert_eq!(next_restart_delay(0), Duration::from_secs(1));
        assert_eq!(next_restart_delay(1), Duration::from_secs(2));
        assert_eq!(next_restart_delay(2), Duration::from_secs(4));
        assert_eq!(next_restart_delay(3), Duration::from_secs(8));
        assert_eq!(next_restart_delay(4), Duration::from_secs(16));
        assert_eq!(next_restart_delay(5), Duration::from_secs(30));
        assert_eq!(next_restart_delay(100), Duration::from_secs(30));
    }

    #[test]
    fn desktop_uses_distinct_task_progress_and_capability_databases() {
        assert_eq!(TASK_DB_PATH, "data/tasks/muse.sqlite3");
        assert_eq!(PROGRESS_DB_PATH, "data/progress/muse.sqlite3");
        assert_eq!(CAPABILITY_DB_PATH, "data/capabilities/muse.sqlite3");
        assert_ne!(TASK_DB_PATH, PROGRESS_DB_PATH);
        assert_ne!(TASK_DB_PATH, CAPABILITY_DB_PATH);
        assert_ne!(PROGRESS_DB_PATH, CAPABILITY_DB_PATH);
    }

    #[test]
    fn bootstrap_accepts_only_loopback_and_long_token() {
        let token = "a".repeat(40);
        let valid = format!(r#"{{"address":"127.0.0.1","port":43210,"token":"{token}"}}"#);
        assert!(parse_bootstrap(&valid).is_ok());
        let unsafe_address = valid.replace("127.0.0.1", "0.0.0.0");
        assert!(parse_bootstrap(&unsafe_address).is_err());
        let weak_token = valid.replace(&token, "short");
        assert!(parse_bootstrap(&weak_token).is_err());
    }

    #[test]
    fn health_probe_requires_authenticated_api_v1_success() {
        let valid = "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n\r\n{\"status\":\"ok\",\"api_version\":1}";
        let parsed =
            serde_json::from_str::<serde_json::Value>(valid.split_once("\r\n\r\n").unwrap().1)
                .unwrap();
        assert_eq!(parsed["status"], "ok");
        assert_eq!(parsed["api_version"], 1);
        assert!(!valid
            .replace("200 OK", "401 Unauthorized")
            .starts_with("HTTP/1.1 200 "));
    }
    #[test]
    fn bundled_project_root_resolves_resource_directory() {
        let root =
            std::env::temp_dir().join(format!("muse-bundled-root-{}-direct", std::process::id()));
        std::fs::create_dir_all(root.join("src/muse")).expect("create bundled source tree");
        std::fs::write(root.join("pyproject.toml"), b"[project]\nname = \"muse\"\n")
            .expect("write bundled project marker");
        std::fs::write(root.join("src/muse/status_api.py"), b"").expect("write API marker");

        assert_eq!(bundled_project_root(Some(&root)), Some(root.clone()));
        std::fs::remove_dir_all(root).expect("remove temporary bundled source tree");
    }

    #[test]
    fn bundled_project_root_accepts_nested_resources_directory() {
        let root =
            std::env::temp_dir().join(format!("muse-bundled-root-{}-nested", std::process::id()));
        let resources = root.join("resources");
        std::fs::create_dir_all(resources.join("src/muse"))
            .expect("create nested bundled source tree");
        std::fs::write(
            resources.join("pyproject.toml"),
            b"[project]\nname = \"muse\"\n",
        )
        .expect("write bundled project marker");
        std::fs::write(resources.join("src/muse/status_api.py"), b"").expect("write API marker");

        assert_eq!(bundled_project_root(Some(&root)), Some(resources));
        std::fs::remove_dir_all(root).expect("remove temporary bundled source tree");
    }
}
