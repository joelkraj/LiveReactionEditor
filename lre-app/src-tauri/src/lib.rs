use std::process::{Child, Command};
use std::sync::Mutex;
use std::path::PathBuf;
use tauri::{Emitter, Manager, State, Window};

/// Holds the Python backend process
struct PythonProcess(Mutex<Option<Child>>);

/// Holds the batch automation Python process
struct BatchProcess(Mutex<Option<Child>>);

/// Holds the hotkey logger Python process
struct HotkeyProcess(Mutex<Option<Child>>);

/// Holds the Shorts Factory batch automation Python process
struct SFBatchProcess(Mutex<Option<Child>>);

/// Holds the Content Manager upload worker Python process
struct CMUploadProcess(Mutex<Option<Child>>);

/// Holds the Telegram bot Python process
struct TelegramBotProcess(Mutex<Option<Child>>);

/// Holds the Research hotkey logger Python process
struct ResearchHotkeyProcess(Mutex<Option<Child>>);

/// Holds the Scheduled Jobs Python process
struct ScheduledJobsProcess(Mutex<Option<Child>>);

/// Get the project root directory (parent of lre-app)
fn get_project_root() -> PathBuf {
    let manifest_dir = std::env::var("CARGO_MANIFEST_DIR")
        .unwrap_or_else(|_| ".".to_string());
    std::path::Path::new(&manifest_dir)
        .parent() // src-tauri -> lre-app
        .and_then(|p| p.parent()) // lre-app -> project root
        .map(|p| p.to_path_buf())
        .unwrap_or_else(|| PathBuf::from(".."))
}

/// Start the Live Chat Python backend
#[tauri::command]
fn start_live_chat(
    process_state: State<'_, PythonProcess>,
    mic_device: String,
    desktop_device: String,
    extra_context: Option<String>,
    youtube_url: Option<String>,
) -> Result<String, String> {
    let mut process_guard = process_state.0.lock().map_err(|e| e.to_string())?;

    if process_guard.is_some() {
        return Err("Process already running".into());
    }

    // Write optional context to temp files to avoid command line length limits
    let temp_dir = get_project_root().join("temp");
    std::fs::create_dir_all(&temp_dir).map_err(|e| format!("Failed to create temp dir: {}", e))?;
    let mut args = vec![
        "main_live.py".to_string(),
        "--device-mic".to_string(),
        mic_device,
        "--device-desktop".to_string(),
        desktop_device,
    ];

    // Add optional extra context args - use temp files for long content
    if let Some(ctx) = extra_context {
        if !ctx.is_empty() {
            if ctx.len() > 100 { // Use temp file for long content
                let temp_path = temp_dir.join(format!("ctx_{}.txt", std::process::id()));
                std::fs::write(&temp_path, ctx).map_err(|e| format!("Failed to write context file: {}", e))?;
                args.push("--extra-context-file".to_string());
                args.push(temp_path.to_string_lossy().to_string());
            } else {
                args.push("--extra-context".to_string());
                args.push(ctx);
            }
        }
    }
    if let Some(url) = youtube_url {
        if !url.is_empty() {
            args.push("--youtube-url".to_string());
            args.push(url);
        }
    }

    // Spawn Python backend
    let child = Command::new("python")
        .args(&args)
        .current_dir(get_project_root())
        .spawn()
        .map_err(|e| format!("Failed to start Python: {}", e))?;

    *process_guard = Some(child);
    Ok("Live chat started successfully".into())
}

/// Stop the Live Chat Python backend
#[tauri::command]
fn stop_live_chat(process_state: State<'_, PythonProcess>) -> Result<String, String> {
    let mut process_guard = process_state.0.lock().map_err(|e| e.to_string())?;

    if let Some(mut child) = process_guard.take() {
        child.kill().map_err(|e| format!("Failed to kill process: {}", e))?;
        Ok("Live chat stopped".into())
    } else {
        Ok("No process was running".into())
    }
}

/// Check if the Live Chat Python backend is running
#[tauri::command]
fn check_live_status(process_state: State<'_, PythonProcess>) -> bool {
    let process_guard = process_state.0.lock().unwrap();
    process_guard.is_some()
}

/// Show the overlay window
#[tauri::command]
fn show_overlay(window: Window) -> Result<(), String> {
    let overlay = window
        .get_webview_window("overlay")
        .ok_or("Overlay window not found")?;
    overlay.show().map_err(|e| e.to_string())?;
    Ok(())
}

/// Hide the overlay window
#[tauri::command]
fn hide_overlay(window: Window) -> Result<(), String> {
    let overlay = window
        .get_webview_window("overlay")
        .ok_or("Overlay window not found")?;
    overlay.hide().map_err(|e| e.to_string())?;
    Ok(())
}

/// List available audio devices by calling Python helper
#[tauri::command]
fn list_audio_devices() -> Result<serde_json::Value, String> {
    // Call Python script to enumerate devices
    let output = std::process::Command::new("python")
        .args(["list_devices.py"])
        .current_dir(get_project_root())
        .output()
        .map_err(|e| format!("Failed to run device enumeration: {}", e))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Device enumeration failed: {}", stderr));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    let devices: serde_json::Value = serde_json::from_str(&stdout)
        .map_err(|e| format!("Failed to parse devices: {}", e))?;

    Ok(devices)
}

fn get_ffmpeg_path_env() -> std::ffi::OsString {
    let mut paths: Vec<std::path::PathBuf> = vec![];
    // Add common FFmpeg installation paths on Windows
    let ffmpeg_paths = [
        r"C:\Program Files\FFmpeg\bin",
        r"C:\Program Files (x86)\FFmpeg\bin",
        r"C:\ffmpeg\bin",
        r"C:\Users\Yeyian PC\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.0.1-full_build\bin",
    ];
    for p in &ffmpeg_paths {
        let p = std::path::Path::new(p);
        if p.exists() {
            paths.push(p.to_path_buf());
            break;
        }
    }
    // Add existing PATH
    paths.extend(std::env::split_paths(&std::env::var_os("PATH").unwrap_or_default()));
    std::env::join_paths(paths).unwrap_or_else(|_| std::ffi::OsString::new())
}

/// Parse Python subprocess stdout: take only the LAST non-empty line as the result JSON.
/// Earlier lines with "progress" are ignored here (handled separately for streaming commands).
fn parse_python_result(stdout: &str) -> Result<serde_json::Value, String> {
    let last_line = stdout
        .lines()
        .map(|l| l.trim())
        .filter(|l| !l.is_empty())
        .last()
        .ok_or_else(|| "No output from Python process".to_string())?;
    serde_json::from_str(last_line)
        .map_err(|e| format!("Failed to parse final result: {} - line: {}", e, last_line))
}

/// Load video and get metadata
#[tauri::command]
async fn editor_load_video(video_path: String) -> Result<serde_json::Value, String> {
    let output = std::process::Command::new("python")
        .args(["editor_api.py", "load_video", "--video", &video_path])
        .current_dir(get_project_root())
        .env("PATH", get_ffmpeg_path_env())
        .output()
        .map_err(|e| format!("Failed to run editor API: {}", e))?;

    let stdout = String::from_utf8_lossy(&output.stdout);
    let result = parse_python_result(&stdout)?;

    if result.get("success").and_then(|v| v.as_bool()) == Some(false) {
        let error = result.get("error").and_then(|v| v.as_str()).unwrap_or("Unknown error");
        return Err(error.to_string());
    }

    Ok(result)
}

/// Add webcam region at timestamp (sequential truncation)
#[tauri::command]
async fn editor_add_webcam_region(
    video_path: String,
    current_regions: serde_json::Value,
    new_region: serde_json::Value,
    timestamp: f64
) -> Result<serde_json::Value, String> {
    let regions_json = serde_json::to_string(&current_regions).map_err(|e| format!("Invalid regions: {}", e))?;
    let region_json = serde_json::to_string(&new_region).map_err(|e| format!("Invalid region: {}", e))?;

    let output = std::process::Command::new("python")
        .args([
            "editor_api.py", "add_webcam_region",
            "--video", &video_path,
            "--webcam-regions", &regions_json,
            "--new-region", &region_json,
            "--timestamp", &timestamp.to_string(),
        ])
        .current_dir(get_project_root())
        .env("PATH", get_ffmpeg_path_env())
        .output()
        .map_err(|e| format!("Failed to run editor API: {}", e))?;

    let stdout = String::from_utf8_lossy(&output.stdout);
    let result = parse_python_result(&stdout)?;

    if result.get("success").and_then(|v| v.as_bool()) == Some(false) {
        let error = result.get("error").and_then(|v| v.as_str()).unwrap_or("Unknown error");
        return Err(error.to_string());
    }

    Ok(result)
}

/// Delete webcam region by ID
#[tauri::command]
async fn editor_delete_webcam_region(
    video_path: String,
    current_regions: serde_json::Value,
    region_id: String
) -> Result<serde_json::Value, String> {
    let regions_json = serde_json::to_string(&current_regions).map_err(|e| format!("Invalid regions: {}", e))?;

    let output = std::process::Command::new("python")
        .args([
            "editor_api.py", "delete_webcam_region",
            "--video", &video_path,
            "--webcam-regions", &regions_json,
            "--region-id", &region_id,
        ])
        .current_dir(get_project_root())
        .env("PATH", get_ffmpeg_path_env())
        .output()
        .map_err(|e| format!("Failed to run editor API: {}", e))?;

    let stdout = String::from_utf8_lossy(&output.stdout);
    let result = parse_python_result(&stdout)?;

    if result.get("success").and_then(|v| v.as_bool()) == Some(false) {
        let error = result.get("error").and_then(|v| v.as_str()).unwrap_or("Unknown error");
        return Err(error.to_string());
    }

    Ok(result)
}

/// Run full audio analysis with zoom generation
#[tauri::command]
async fn editor_analyze(
    video_path: String,
    mic_track: i32,
    desktop_track: i32,
    webcam_regions: Option<serde_json::Value>,
    silence_threshold_db: f64,
    min_silence_duration: f64,
    max_zoom: f64,
    zoom_speed: String,
) -> Result<serde_json::Value, String> {
    let regions_json = webcam_regions
        .map(|r| serde_json::to_string(&r).unwrap_or_else(|_| "[]".to_string()))
        .unwrap_or_else(|| "[]".to_string());

    let output = std::process::Command::new("python")
        .args([
            "editor_api.py", "analyze",
            "--video", &video_path,
            "--mic-track", &mic_track.to_string(),
            "--desktop-track", &desktop_track.to_string(),
            "--webcam-regions", &regions_json,
            "--silence-threshold-db", &silence_threshold_db.to_string(),
            "--min-silence-duration", &min_silence_duration.to_string(),
            "--max-zoom", &max_zoom.to_string(),
            "--zoom-speed", &zoom_speed,
        ])
        .current_dir(get_project_root())
        .env("PATH", get_ffmpeg_path_env())
        .output()
        .map_err(|e| format!("Failed to run editor API: {}", e))?;

    let stdout = String::from_utf8_lossy(&output.stdout);
    let stderr = String::from_utf8_lossy(&output.stderr);

    // Log Python stderr (diagnostic info) to Tauri console
    if !stderr.is_empty() {
        eprintln!("[editor_analyze] Python stderr:\n{}", stderr);
    }

    let result = parse_python_result(&stdout)?;

    if result.get("success").and_then(|v| v.as_bool()) == Some(false) {
        let error = result.get("error").and_then(|v| v.as_str()).unwrap_or("Unknown error");
        return Err(format!("{}\n--- Python logs ---\n{}", error, stderr));
    }

    Ok(result)
}

/// Get preview frame at timestamp
#[tauri::command]
async fn editor_preview_frame(video_path: String, timestamp: f64) -> Result<serde_json::Value, String> {
    let output = std::process::Command::new("python")
        .args([
            "editor_api.py", "preview_frame", 
            "--video", &video_path,
            "--timestamp", &timestamp.to_string()
        ])
        .current_dir(get_project_root())
        .env("PATH", get_ffmpeg_path_env())
        .output()
        .map_err(|e| format!("Failed to run editor API: {}", e))?;

    let stdout = String::from_utf8_lossy(&output.stdout);
    let result = parse_python_result(&stdout)?;

    if result.get("success").and_then(|v| v.as_bool()) == Some(false) {
        let error = result.get("error").and_then(|v| v.as_str()).unwrap_or("Unknown error");
        return Err(error.to_string());
    }

    Ok(result)
}

/// Export edited video with progress streaming
#[tauri::command]
async fn editor_export(
    app: tauri::AppHandle,
    video_path: String,
    output_path: String,
    segments: serde_json::Value,
    zoom_windows: serde_json::Value,
    webcam_regions: Option<serde_json::Value>,
    mic_track: Option<i32>,
    desktop_track: Option<i32>,
    video_width: Option<i32>,
    video_height: Option<i32>,
) -> Result<serde_json::Value, String> {
    use std::io::{BufRead, BufReader};
    use std::process::Stdio;

    // Write all export data to a single temp JSON file
    let temp_dir = std::env::temp_dir();
    let data_file = temp_dir.join("lre_export_data.json");

    let export_data = serde_json::json!({
        "video_path": video_path,
        "output_path": output_path,
        "segments": segments,
        "zoom_windows": zoom_windows,
        "webcam_regions": webcam_regions.unwrap_or_else(|| serde_json::json!([])),
        "mic_track": mic_track.unwrap_or(0),
        "desktop_track": desktop_track.unwrap_or(-1),
        "video_width": video_width.unwrap_or(1920),
        "video_height": video_height.unwrap_or(1080),
    });

    let data_json = serde_json::to_string(&export_data)
        .map_err(|e| format!("Failed to serialize export data: {}", e))?;
    std::fs::write(&data_file, &data_json)
        .map_err(|e| format!("Failed to write data file: {}", e))?;

    let mut child = std::process::Command::new("python")
        .args([
            "editor_api.py", "export",
            "--data-file", data_file.to_str().unwrap_or(""),
        ])
        .current_dir(get_project_root())
        .env("PATH", get_ffmpeg_path_env())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| format!("Failed to start export: {}", e))?;

    // Stream stdout for progress updates — progress lines are emitted before the final result
    let stdout_pipe = child.stdout.take();
    let stderr_pipe = child.stderr.take();
    let app_clone = app.clone();

    let stdout_handle = std::thread::spawn(move || -> String {
        let mut all_output = String::new();
        if let Some(stdout) = stdout_pipe {
            let reader = BufReader::new(stdout);
            for line in reader.lines().flatten() {
                // Try to parse as progress and emit event
                if line.contains("\"progress\"") {
                    if let Ok(progress) = serde_json::from_str::<serde_json::Value>(&line) {
                        let _ = app_clone.emit("export_progress", &progress);
                    }
                }
                all_output.push_str(&line);
                all_output.push('\n');
            }
        }
        all_output
    });

    // Drain stderr on a separate thread to prevent pipe buffer deadlock
    let stderr_handle = std::thread::spawn(move || -> String {
        let mut all_stderr = String::new();
        if let Some(stderr) = stderr_pipe {
            let reader = BufReader::new(stderr);
            for line in reader.lines().flatten() {
                all_stderr.push_str(&line);
                all_stderr.push('\n');
            }
        }
        all_stderr
    });

    // Wait for process to complete
    let status = child.wait()
        .map_err(|e| format!("Export process failed: {}", e))?;

    // Get all stdout
    let all_stdout = stdout_handle.join()
        .map_err(|_| "Failed to join stdout reader thread".to_string())?;

    // Get all stderr and print diagnostics
    let all_stderr = stderr_handle.join()
        .map_err(|_| "Failed to join stderr reader thread".to_string())?;
    if !all_stderr.is_empty() {
        eprintln!("[editor_export] Python stderr:\n{}", all_stderr);
    }

    // Clean up temp file
    let _ = std::fs::remove_file(&data_file);

    if all_stdout.trim().is_empty() {
        return Err(format!(
            "Python export crashed with no output. Exit code: {:?}.",
            status.code()
        ));
    }

    let result = parse_python_result(&all_stdout)?;

    if result.get("success").and_then(|v| v.as_bool()) == Some(false) {
        let error = result.get("error").and_then(|v| v.as_str()).unwrap_or("Unknown error");
        return Err(error.to_string());
    }

    Ok(result)
}

/// Start batch watching (long-lived process)
#[tauri::command]
fn batch_start_watching(
    app: tauri::AppHandle,
    batch_state: State<'_, BatchProcess>,
    workspace_path: String,
) -> Result<String, String> {
    use std::io::{BufRead, BufReader};
    use std::process::Stdio;

    let mut guard = batch_state.0.lock().map_err(|e| e.to_string())?;
    if guard.is_some() {
        return Err("Batch process already running".into());
    }

    let mut child = Command::new("python")
        .args(["batch_api.py", "start", "--workspace-path", &workspace_path])
        .current_dir(get_project_root())
        .env("PATH", get_ffmpeg_path_env())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| format!("Failed to start batch process: {}", e))?;

    let stdout_pipe = child.stdout.take();
    let app_clone = app.clone();
    std::thread::spawn(move || {
        if let Some(stdout) = stdout_pipe {
            let reader = BufReader::new(stdout);
            for line in reader.lines().flatten() {
                if let Ok(event) = serde_json::from_str::<serde_json::Value>(&line) {
                    let _ = app_clone.emit("batch_event", &event);
                }
            }
        }
    });

    let stderr_pipe = child.stderr.take();
    std::thread::spawn(move || {
        if let Some(stderr) = stderr_pipe {
            let reader = BufReader::new(stderr);
            for line in reader.lines().flatten() {
                eprintln!("[batch] {}", line);
            }
        }
    });

    *guard = Some(child);
    Ok("Batch watching started".into())
}

/// Stop batch watching
#[tauri::command]
fn batch_stop_watching(batch_state: State<'_, BatchProcess>) -> Result<String, String> {
    let mut guard = batch_state.0.lock().map_err(|e| e.to_string())?;
    if let Some(mut child) = guard.take() {
        child.kill().map_err(|e| format!("Failed to kill batch process: {}", e))?;
        Ok("Batch watching stopped".into())
    } else {
        Ok("No batch process was running".into())
    }
}

/// Check if batch process is running
#[tauri::command]
fn batch_is_running(batch_state: State<'_, BatchProcess>) -> bool {
    let guard = batch_state.0.lock().unwrap();
    guard.is_some()
}

/// Get all batch jobs from the database
#[tauri::command]
async fn batch_get_jobs(workspace_path: String) -> Result<serde_json::Value, String> {
    let output = Command::new("python")
        .args(["batch_api.py", "list_jobs", "--workspace-path", &workspace_path])
        .current_dir(get_project_root())
        .output()
        .map_err(|e| format!("Failed to list batch jobs: {}", e))?;

    let stdout = String::from_utf8_lossy(&output.stdout);
    let result = parse_python_result(&stdout)?;

    if result.get("success").and_then(|v| v.as_bool()) == Some(false) {
        let error = result.get("error").and_then(|v| v.as_str()).unwrap_or("Unknown error");
        return Err(error.to_string());
    }

    Ok(result)
}

/// Delete a batch job
#[tauri::command]
async fn batch_delete_job(workspace_path: String, job_id: String) -> Result<serde_json::Value, String> {
    let output = Command::new("python")
        .args(["batch_api.py", "delete_job", "--workspace-path", &workspace_path, "--job-id", &job_id])
        .current_dir(get_project_root())
        .output()
        .map_err(|e| format!("Failed to delete batch job: {}", e))?;

    let stdout = String::from_utf8_lossy(&output.stdout);
    let result = parse_python_result(&stdout)?;

    if result.get("success").and_then(|v| v.as_bool()) == Some(false) {
        let error = result.get("error").and_then(|v| v.as_str()).unwrap_or("Unknown error");
        return Err(error.to_string());
    }

    Ok(result)
}

/// Get batch configuration (webcam regions, analysis settings)
#[tauri::command]
async fn batch_get_config(workspace_path: String) -> Result<serde_json::Value, String> {
    let config_path = std::path::Path::new(&workspace_path).join("batch_config.json");

    if config_path.exists() {
        let content = std::fs::read_to_string(&config_path)
            .map_err(|e| format!("Failed to read batch config: {}", e))?;
        let config: serde_json::Value = serde_json::from_str(&content)
            .map_err(|e| format!("Failed to parse batch config: {}", e))?;
        Ok(config)
    } else {
        Ok(serde_json::json!({}))
    }
}

/// Set webcam regions for batch processing
#[tauri::command]
async fn batch_set_webcam_regions(workspace_path: String, regions: serde_json::Value) -> Result<String, String> {
    let config_path = std::path::Path::new(&workspace_path).join("batch_config.json");

    let mut config = if config_path.exists() {
        let content = std::fs::read_to_string(&config_path)
            .map_err(|e| format!("Failed to read batch config: {}", e))?;
        serde_json::from_str(&content)
            .map_err(|e| format!("Failed to parse batch config: {}", e))?
    } else {
        serde_json::json!({})
    };

    config["webcam_regions"] = regions;

    std::fs::write(&config_path, serde_json::to_string_pretty(&config).unwrap())
        .map_err(|e| format!("Failed to write batch config: {}", e))?;

    Ok("Webcam regions saved".into())
}

/// Set analysis config for batch processing
#[tauri::command]
async fn batch_set_analysis_config(workspace_path: String, config: serde_json::Value) -> Result<String, String> {
    let config_path = std::path::Path::new(&workspace_path).join("batch_config.json");

    let mut batch_config = if config_path.exists() {
        let content = std::fs::read_to_string(&config_path)
            .map_err(|e| format!("Failed to read batch config: {}", e))?;
        serde_json::from_str(&content)
            .map_err(|e| format!("Failed to parse batch config: {}", e))?
    } else {
        serde_json::json!({})
    };

    batch_config["analysis_config"] = config;

    std::fs::write(&config_path, serde_json::to_string_pretty(&batch_config).unwrap())
        .map_err(|e| format!("Failed to write batch config: {}", e))?;

    Ok("Analysis config saved".into())
}

/// Set track config (mic_track, desktop_track) for batch processing
#[tauri::command]
async fn batch_set_track_config(workspace_path: String, mic_track: i32, desktop_track: i32) -> Result<String, String> {
    let config_path = std::path::Path::new(&workspace_path).join("batch_config.json");

    let mut config = if config_path.exists() {
        let content = std::fs::read_to_string(&config_path)
            .map_err(|e| format!("Failed to read batch config: {}", e))?;
        serde_json::from_str(&content)
            .map_err(|e| format!("Failed to parse batch config: {}", e))?
    } else {
        serde_json::json!({})
    };

    config["mic_track"] = serde_json::json!(mic_track);
    config["desktop_track"] = serde_json::json!(desktop_track);

    std::fs::write(&config_path, serde_json::to_string_pretty(&config).unwrap())
        .map_err(|e| format!("Failed to write batch config: {}", e))?;

    Ok("Track config saved".into())
}

// ---------------------------------------------------------------------------
// Shorts Factory commands
// ---------------------------------------------------------------------------

/// Analyze a scrolling session for clip detection (streaming progress)
#[tauri::command]
async fn sf_analyze_session(
    app: tauri::AppHandle,
    workspace_path: String,
    video_path: String,
    mic_track: Option<i32>,
    desktop_track: Option<i32>,
) -> Result<serde_json::Value, String> {
    use std::io::{BufRead, BufReader};
    use std::process::Stdio;

    let mic = mic_track.unwrap_or(0);
    let desktop = desktop_track.unwrap_or(1);

    let mut child = Command::new("python")
        .args([
            "-m", "core.shorts_factory.factory_api",
            "analyze_session",
            "--workspace", &workspace_path,
            "--video", &video_path,
            "--mic-track", &mic.to_string(),
            "--desktop-track", &desktop.to_string(),
        ])
        .current_dir(get_project_root())
        .env("PATH", get_ffmpeg_path_env())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| format!("Failed to start SF analysis: {}", e))?;

    let stdout_pipe = child.stdout.take();
    let stderr_pipe = child.stderr.take();
    let app_clone = app.clone();

    let stdout_handle = std::thread::spawn(move || -> String {
        let mut all_output = String::new();
        if let Some(stdout) = stdout_pipe {
            let reader = BufReader::new(stdout);
            for line in reader.lines().flatten() {
                if let Ok(event) = serde_json::from_str::<serde_json::Value>(&line) {
                    let _ = app_clone.emit("sf_event", &event);
                }
                all_output.push_str(&line);
                all_output.push('\n');
            }
        }
        all_output
    });

    let stderr_handle = std::thread::spawn(move || -> String {
        let mut all_stderr = String::new();
        if let Some(stderr) = stderr_pipe {
            let reader = BufReader::new(stderr);
            for line in reader.lines().flatten() {
                all_stderr.push_str(&line);
                all_stderr.push('\n');
            }
        }
        all_stderr
    });

    let status = child.wait()
        .map_err(|e| format!("SF analysis process failed: {}", e))?;

    let all_stdout = stdout_handle.join()
        .map_err(|_| "Failed to join stdout reader".to_string())?;
    let all_stderr = stderr_handle.join()
        .map_err(|_| "Failed to join stderr reader".to_string())?;

    if !all_stderr.is_empty() {
        eprintln!("[sf_analyze] Python stderr:\n{}", all_stderr);
    }

    if all_stdout.trim().is_empty() {
        return Err(format!("SF analysis crashed. Exit code: {:?}", status.code()));
    }

    let result = parse_python_result(&all_stdout)?;
    Ok(result)
}

/// List all Shorts Factory sessions
#[tauri::command]
async fn sf_list_sessions(workspace_path: String) -> Result<serde_json::Value, String> {
    let output = Command::new("python")
        .args([
            "-m", "core.shorts_factory.factory_api",
            "list_sessions",
            "--workspace", &workspace_path,
        ])
        .current_dir(get_project_root())
        .output()
        .map_err(|e| format!("Failed to list SF sessions: {}", e))?;

    let stdout = String::from_utf8_lossy(&output.stdout);
    parse_python_result(&stdout)
}

/// Get clips for a session
#[tauri::command]
async fn sf_get_clips(workspace_path: String, session_id: String) -> Result<serde_json::Value, String> {
    let output = Command::new("python")
        .args([
            "-m", "core.shorts_factory.factory_api",
            "get_clips",
            "--workspace", &workspace_path,
            "--session-id", &session_id,
        ])
        .current_dir(get_project_root())
        .output()
        .map_err(|e| format!("Failed to get SF clips: {}", e))?;

    let stdout = String::from_utf8_lossy(&output.stdout);
    parse_python_result(&stdout)
}

/// Export selected clips as 9:16 shorts (streaming progress)
#[tauri::command]
async fn sf_export_clips(
    app: tauri::AppHandle,
    workspace_path: String,
    session_id: String,
    clip_ids: String,
    mic_track: Option<i32>,
    desktop_track: Option<i32>,
    mic_volume: Option<f64>,
    desktop_volume: Option<f64>,
    enable_captions: Option<bool>,
    enable_face_zoom: Option<bool>,
    auto_detect_player: Option<bool>,
    caption_font_size: Option<i32>,
    caption_font_name: Option<String>,
    whisper_model_size: Option<String>,
) -> Result<serde_json::Value, String> {
    use std::io::{BufRead, BufReader};
    use std::process::Stdio;

    let mic = mic_track.unwrap_or(0);
    let desktop = desktop_track.unwrap_or(1);
    let mic_vol = mic_volume.unwrap_or(1.0);
    let desk_vol = desktop_volume.unwrap_or(0.8);
    let captions = enable_captions.unwrap_or(false);
    let face_zoom = enable_face_zoom.unwrap_or(false);
    let auto_detect = auto_detect_player.unwrap_or(false);
    let font_size = caption_font_size.unwrap_or(64);
    let font_name = caption_font_name.unwrap_or_else(|| "Komika Axis".to_string());
    let whisper_model = whisper_model_size.unwrap_or_else(|| "base".to_string());

    let mut args_vec = vec![
        "-m".to_string(), "core.shorts_factory.factory_api".to_string(),
        "export_clips".to_string(),
        "--workspace".to_string(), workspace_path.clone(),
        "--session-id".to_string(), session_id.clone(),
        "--clip-ids".to_string(), clip_ids.clone(),
        "--mic-track".to_string(), mic.to_string(),
        "--desktop-track".to_string(), desktop.to_string(),
        "--mic-volume".to_string(), mic_vol.to_string(),
        "--desktop-volume".to_string(), desk_vol.to_string(),
        "--caption-font-size".to_string(), font_size.to_string(),
        "--caption-font-name".to_string(), font_name,
        "--whisper-model-size".to_string(), whisper_model,
    ];
    if captions {
        args_vec.push("--enable-captions".to_string());
    }
    if face_zoom {
        args_vec.push("--enable-face-zoom".to_string());
    }
    if auto_detect {
        args_vec.push("--auto-detect-player".to_string());
    }

    let args_refs: Vec<&str> = args_vec.iter().map(|s| s.as_str()).collect();

    let mut child = Command::new("python")
        .args(&args_refs)
        .current_dir(get_project_root())
        .env("PATH", get_ffmpeg_path_env())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| format!("Failed to start SF export: {}", e))?;

    let stdout_pipe = child.stdout.take();
    let stderr_pipe = child.stderr.take();
    let app_clone = app.clone();

    let stdout_handle = std::thread::spawn(move || -> String {
        let mut all_output = String::new();
        if let Some(stdout) = stdout_pipe {
            let reader = BufReader::new(stdout);
            for line in reader.lines().flatten() {
                if let Ok(event) = serde_json::from_str::<serde_json::Value>(&line) {
                    let _ = app_clone.emit("sf_event", &event);
                }
                all_output.push_str(&line);
                all_output.push('\n');
            }
        }
        all_output
    });

    let stderr_handle = std::thread::spawn(move || -> String {
        let mut all_stderr = String::new();
        if let Some(stderr) = stderr_pipe {
            let reader = BufReader::new(stderr);
            for line in reader.lines().flatten() {
                all_stderr.push_str(&line);
                all_stderr.push('\n');
            }
        }
        all_stderr
    });

    let status = child.wait()
        .map_err(|e| format!("SF export process failed: {}", e))?;

    let all_stdout = stdout_handle.join()
        .map_err(|_| "Failed to join stdout reader".to_string())?;
    let all_stderr = stderr_handle.join()
        .map_err(|_| "Failed to join stderr reader".to_string())?;

    if !all_stderr.is_empty() {
        eprintln!("[sf_export] Python stderr:\n{}", all_stderr);
    }

    if all_stdout.trim().is_empty() {
        return Err(format!("SF export crashed. Exit code: {:?}", status.code()));
    }

    let result = parse_python_result(&all_stdout)?;
    Ok(result)
}

/// Delete a Shorts Factory session and its clips
#[tauri::command]
async fn sf_delete_session(workspace_path: String, session_id: String) -> Result<serde_json::Value, String> {
    let output = Command::new("python")
        .args([
            "-m", "core.shorts_factory.factory_api",
            "delete_session",
            "--workspace", &workspace_path,
            "--session-id", &session_id,
        ])
        .current_dir(get_project_root())
        .output()
        .map_err(|e| format!("Failed to delete SF session: {}", e))?;

    let stdout = String::from_utf8_lossy(&output.stdout);
    parse_python_result(&stdout)
}

/// Start the hotkey logger for Shorts Factory recording
#[tauri::command]
fn sf_start_hotkey_logger(
    hotkey_state: State<'_, HotkeyProcess>,
    workspace_path: String,
    session_name: String,
) -> Result<String, String> {
    let mut guard = hotkey_state.0.lock().map_err(|e| e.to_string())?;
    if guard.is_some() {
        return Err("Hotkey logger already running".into());
    }

    // Build marker file path in shorts_factory/inbox/
    let marker_path = std::path::Path::new(&workspace_path)
        .join("shorts_factory")
        .join("inbox")
        .join(format!("{}_markers.json", session_name));

    // Ensure directory exists
    if let Some(parent) = marker_path.parent() {
        std::fs::create_dir_all(parent)
            .map_err(|e| format!("Failed to create marker directory: {}", e))?;
    }

    let child = Command::new("python")
        .args([
            "-m", "core.shorts_factory.hotkey_logger",
            "--marker-file", marker_path.to_str().unwrap_or(""),
            "--video-file", &session_name,
        ])
        .current_dir(get_project_root())
        .spawn()
        .map_err(|e| format!("Failed to start hotkey logger: {}", e))?;

    *guard = Some(child);
    Ok(marker_path.to_string_lossy().to_string())
}

/// Stop the hotkey logger
#[tauri::command]
fn sf_stop_hotkey_logger(hotkey_state: State<'_, HotkeyProcess>) -> Result<String, String> {
    let mut guard = hotkey_state.0.lock().map_err(|e| e.to_string())?;
    if let Some(mut child) = guard.take() {
        child.kill().map_err(|e| format!("Failed to kill hotkey logger: {}", e))?;
        Ok("Hotkey logger stopped".into())
    } else {
        Ok("No hotkey logger was running".into())
    }
}

/// Check if hotkey logger is running
#[tauri::command]
fn sf_hotkey_is_running(hotkey_state: State<'_, HotkeyProcess>) -> bool {
    let guard = hotkey_state.0.lock().unwrap();
    guard.is_some()
}

/// Initialize workspace directory structure
#[tauri::command]
async fn workspace_setup(base_path: String) -> Result<serde_json::Value, String> {
    let output = Command::new("python")
        .args(["editor_api.py", "workspace_setup", "--base-path", &base_path])
        .current_dir(get_project_root())
        .output()
        .map_err(|e| format!("Failed to run workspace setup: {}", e))?;

    let stdout = String::from_utf8_lossy(&output.stdout);
    let result = parse_python_result(&stdout)?;

    if result.get("success").and_then(|v| v.as_bool()) == Some(false) {
        let error = result.get("error").and_then(|v| v.as_str()).unwrap_or("Unknown error");
        return Err(error.to_string());
    }

    Ok(result)
}

/// Get workspace paths for a given base directory
#[tauri::command]
async fn workspace_get_paths(base_path: String) -> Result<serde_json::Value, String> {
    let output = Command::new("python")
        .args(["editor_api.py", "workspace_get_paths", "--base-path", &base_path])
        .current_dir(get_project_root())
        .output()
        .map_err(|e| format!("Failed to get workspace paths: {}", e))?;

    let stdout = String::from_utf8_lossy(&output.stdout);
    let result = parse_python_result(&stdout)?;

    if result.get("success").and_then(|v| v.as_bool()) == Some(false) {
        let error = result.get("error").and_then(|v| v.as_str()).unwrap_or("Unknown error");
        return Err(error.to_string());
    }

    Ok(result)
}

/// Show file in folder
#[tauri::command]
async fn show_in_folder(path: String) -> Result<(), String> {
    use std::process::Command;
    
    let path_obj = std::path::Path::new(&path);
    let parent = path_obj.parent()
        .map(|p| p.to_str().unwrap_or(""))
        .unwrap_or("");
    
    if parent.is_empty() {
        return Err("Invalid path".to_string());
    }
    
    #[cfg(target_os = "windows")]
    {
        Command::new("explorer")
            .args(["/select,", &path])
            .spawn()
            .map_err(|e| format!("Failed to open folder: {}", e))?;
    }
    
    #[cfg(target_os = "macos")]
    {
        Command::new("open")
            .args(["-R", &path])
            .spawn()
            .map_err(|e| format!("Failed to open folder: {}", e))?;
    }
    
    #[cfg(target_os = "linux")]
    {
        Command::new("xdg-open")
            .arg(parent)
            .spawn()
            .map_err(|e| format!("Failed to open folder: {}", e))?;
    }
    
    Ok(())
}

/// Start Shorts Factory batch automation (long-lived watcher + runner)
#[tauri::command]
fn sf_batch_start(
    app: tauri::AppHandle,
    sf_batch_state: State<'_, SFBatchProcess>,
    workspace_path: String,
) -> Result<String, String> {
    let mut guard = sf_batch_state.0.lock().map_err(|e| e.to_string())?;
    if guard.is_some() {
        return Err("SF batch automation already running".into());
    }

    let child = Command::new("python")
        .args(["sf_batch_api.py", "start", "--workspace-path", &workspace_path])
        .current_dir(get_project_root())
        .env("PATH", get_ffmpeg_path_env())
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::piped())
        .spawn()
        .map_err(|e| format!("Failed to start SF batch automation: {}", e))?;

    // Stream stdout events to frontend
    let app_clone = app.clone();
    let mut child_for_thread = child;
    let stdout = child_for_thread.stdout.take();

    if let Some(stdout) = stdout {
        let app_stream = app_clone.clone();
        std::thread::spawn(move || {
            use std::io::{BufRead, BufReader};
            let reader = BufReader::new(stdout);
            for line in reader.lines().flatten() {
                if let Ok(event) = serde_json::from_str::<serde_json::Value>(&line) {
                    let _ = app_stream.emit("sf_batch_event", &event);
                }
            }
        });
    }

    *guard = Some(child_for_thread);
    Ok("SF batch automation started".into())
}

/// Stop Shorts Factory batch automation
#[tauri::command]
fn sf_batch_stop(sf_batch_state: State<'_, SFBatchProcess>) -> Result<String, String> {
    let mut guard = sf_batch_state.0.lock().map_err(|e| e.to_string())?;
    if let Some(mut child) = guard.take() {
        child.kill().map_err(|e| format!("Failed to kill SF batch process: {}", e))?;
        Ok("SF batch automation stopped".into())
    } else {
        Ok("No SF batch automation was running".into())
    }
}

/// Check if SF batch automation is running
#[tauri::command]
fn sf_batch_is_running(sf_batch_state: State<'_, SFBatchProcess>) -> bool {
    let guard = sf_batch_state.0.lock().unwrap();
    guard.is_some()
}

/// List SF batch jobs
#[tauri::command]
async fn sf_batch_get_jobs(workspace_path: String) -> Result<serde_json::Value, String> {
    let output = Command::new("python")
        .args(["sf_batch_api.py", "list_jobs", "--workspace-path", &workspace_path])
        .current_dir(get_project_root())
        .env("PATH", get_ffmpeg_path_env())
        .output()
        .map_err(|e| format!("Failed to list SF batch jobs: {}", e))?;

    let stdout = String::from_utf8_lossy(&output.stdout);
    parse_python_result(&stdout)
}

/// Delete an SF batch job
#[tauri::command]
async fn sf_batch_delete_job(workspace_path: String, job_id: String) -> Result<serde_json::Value, String> {
    let output = Command::new("python")
        .args(["sf_batch_api.py", "delete_job", "--workspace-path", &workspace_path, "--job-id", &job_id])
        .current_dir(get_project_root())
        .env("PATH", get_ffmpeg_path_env())
        .output()
        .map_err(|e| format!("Failed to delete SF batch job: {}", e))?;

    let stdout = String::from_utf8_lossy(&output.stdout);
    parse_python_result(&stdout)
}

// ---------------------------------------------------------------------------
// Research Hotkey Logger commands
// ---------------------------------------------------------------------------

/// Start the research hotkey logger for recording sessions
#[tauri::command]
fn research_start_hotkey_logger(
    research_hotkey_state: State<'_, ResearchHotkeyProcess>,
    workspace_path: String,
    session_type: String,
    queue_file: Option<String>,
) -> Result<String, String> {
    let mut guard = research_hotkey_state.0.lock().map_err(|e| e.to_string())?;
    if guard.is_some() {
        return Err("Research hotkey logger already running".into());
    }

    // Build marker file path in research/sessions/
    let timestamp = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);
    let marker_path = std::path::Path::new(&workspace_path)
        .join("research")
        .join("sessions")
        .join(format!("research_{}_markers.json", timestamp));

    // Ensure directory exists
    if let Some(parent) = marker_path.parent() {
        std::fs::create_dir_all(parent)
            .map_err(|e| format!("Failed to create research sessions directory: {}", e))?;
    }

    let mut args = vec![
        "-m".to_string(),
        "core.content_manager.research_hotkey_logger".to_string(),
        "--marker-file".to_string(),
        marker_path.to_string_lossy().to_string(),
        "--session-type".to_string(),
        session_type,
    ];

    if let Some(qf) = queue_file {
        if !qf.is_empty() {
            args.push("--queue-file".to_string());
            args.push(qf);
        }
    }

    let args_refs: Vec<&str> = args.iter().map(|s| s.as_str()).collect();

    let child = Command::new("python")
        .args(&args_refs)
        .current_dir(get_project_root())
        .spawn()
        .map_err(|e| format!("Failed to start research hotkey logger: {}", e))?;

    *guard = Some(child);
    Ok(marker_path.to_string_lossy().to_string())
}

/// Stop the research hotkey logger
#[tauri::command]
fn research_stop_hotkey_logger(research_hotkey_state: State<'_, ResearchHotkeyProcess>) -> Result<String, String> {
    let mut guard = research_hotkey_state.0.lock().map_err(|e| e.to_string())?;
    if let Some(mut child) = guard.take() {
        child.kill().map_err(|e| format!("Failed to kill research hotkey logger: {}", e))?;
        Ok("Research hotkey logger stopped".into())
    } else {
        Ok("No research hotkey logger was running".into())
    }
}

/// Check if Research hotkey logger is running
#[tauri::command]
fn research_hotkey_is_running(research_hotkey_state: State<'_, ResearchHotkeyProcess>) -> bool {
    let guard = research_hotkey_state.0.lock().unwrap();
    guard.is_some()
}

/// Start the Scheduled Jobs service (nightly research, etc.)
#[tauri::command]
fn scheduled_jobs_start(
    scheduled_jobs_state: State<'_, ScheduledJobsProcess>,
    workspace_path: String,
) -> Result<String, String> {
    use std::io::{BufRead, BufReader};
    use std::process::Stdio;

    let mut guard = scheduled_jobs_state.0.lock().map_err(|e| e.to_string())?;
    if guard.is_some() {
        return Err("Scheduled jobs service already running".into());
    }

    let mut child = Command::new("python")
        .args(["-m", "core.content_manager.scheduled_jobs", &workspace_path])
        .current_dir(get_project_root())
        .env("PATH", get_ffmpeg_path_env())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| format!("Failed to start scheduled jobs service: {}", e))?;

    let stderr = child.stderr.take();
    std::thread::spawn(move || {
        if let Some(stderr) = stderr {
            let reader = BufReader::new(stderr);
            for line in reader.lines().flatten() {
                eprintln!("[scheduled_jobs] {}", line);
            }
        }
    });

    *guard = Some(child);
    Ok("Scheduled jobs service started".into())
}

/// Stop the Scheduled Jobs service
#[tauri::command]
fn scheduled_jobs_stop(scheduled_jobs_state: State<'_, ScheduledJobsProcess>) -> Result<String, String> {
    let mut guard = scheduled_jobs_state.0.lock().map_err(|e| e.to_string())?;
    if let Some(mut child) = guard.take() {
        child.kill().map_err(|e| format!("Failed to kill scheduled jobs service: {}", e))?;
        Ok("Scheduled jobs service stopped".into())
    } else {
        Ok("No scheduled jobs service was running".into())
    }
}

/// Check if Scheduled Jobs service is running
#[tauri::command]
fn scheduled_jobs_is_running(scheduled_jobs_state: State<'_, ScheduledJobsProcess>) -> bool {
    let guard = scheduled_jobs_state.0.lock().unwrap();
    guard.is_some()
}

// ---------------------------------------------------------------------------
// Content Manager commands
// ---------------------------------------------------------------------------

/// Generic Content Manager command dispatcher — calls cm_api.py
/// Supports both short-lived (scan, list, classify) and streaming (classify_all, run_cycle)
#[tauri::command]
async fn cm_command(
    app: tauri::AppHandle,
    workspace_path: String,
    command: String,
    args: Option<String>,
) -> Result<serde_json::Value, String> {
    use std::io::{BufRead, BufReader};
    use std::process::Stdio;

    let mut cmd_args = vec![
        "cm_api.py".to_string(),
        command.clone(),
        "--workspace-path".to_string(),
        workspace_path.clone(),
    ];

    // Parse extra args from JSON object {"content-id": "abc", "name": "foo"}
    if let Some(args_str) = args {
        if let Ok(args_map) = serde_json::from_str::<serde_json::Map<String, serde_json::Value>>(&args_str) {
            for (key, value) in args_map {
                let val_str = match &value {
                    serde_json::Value::String(s) => s.clone(),
                    other => other.to_string().trim_matches('"').to_string(),
                };
                if !val_str.is_empty() {
                    cmd_args.push(format!("--{}", key));
                    cmd_args.push(val_str);
                }
            }
        }
    }

    let args_refs: Vec<&str> = cmd_args.iter().map(|s| s.as_str()).collect();

    let mut child = Command::new("python")
        .args(&args_refs)
        .current_dir(get_project_root())
        .env("PATH", get_ffmpeg_path_env())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| format!("Failed to start CM command '{}': {}", command, e))?;

    let stdout_pipe = child.stdout.take();
    let stderr_pipe = child.stderr.take();
    let app_clone = app.clone();

    // Stream stdout — emit progress events, collect final result
    let stdout_handle = std::thread::spawn(move || -> String {
        let mut all_output = String::new();
        if let Some(stdout) = stdout_pipe {
            let reader = BufReader::new(stdout);
            for line in reader.lines().flatten() {
                // Emit progress events to frontend
                if line.contains("\"type\"") || line.contains("\"progress\"") {
                    if let Ok(event) = serde_json::from_str::<serde_json::Value>(&line) {
                        let _ = app_clone.emit("cm_event", &event);
                    }
                }
                all_output.push_str(&line);
                all_output.push('\n');
            }
        }
        all_output
    });

    let stderr_handle = std::thread::spawn(move || -> String {
        let mut all_stderr = String::new();
        if let Some(stderr) = stderr_pipe {
            let reader = BufReader::new(stderr);
            for line in reader.lines().flatten() {
                all_stderr.push_str(&line);
                all_stderr.push('\n');
            }
        }
        all_stderr
    });

    let status = child.wait()
        .map_err(|e| format!("CM command '{}' failed: {}", command, e))?;

    let all_stdout = stdout_handle.join()
        .map_err(|_| "Failed to join stdout reader".to_string())?;
    let all_stderr = stderr_handle.join()
        .map_err(|_| "Failed to join stderr reader".to_string())?;

    if !all_stderr.is_empty() {
        eprintln!("[cm_command:{}] Python stderr:\n{}", command, all_stderr);
    }

    if all_stdout.trim().is_empty() {
        return Err(format!("CM command '{}' produced no output. Exit code: {:?}", command, status.code()));
    }

    let result = parse_python_result(&all_stdout)?;
    Ok(result)
}

/// Start the upload worker (long-lived process)
#[tauri::command]
fn cm_upload_start(
    app: tauri::AppHandle,
    cm_upload_state: State<'_, CMUploadProcess>,
    workspace_path: String,
) -> Result<String, String> {
    use std::io::{BufRead, BufReader};
    use std::process::Stdio;

    let mut guard = cm_upload_state.0.lock().map_err(|e| e.to_string())?;
    if guard.is_some() {
        return Err("Upload worker already running".into());
    }

    let mut child = Command::new("python")
        .args(["upload_api.py", "run_worker", "--workspace-path", &workspace_path])
        .current_dir(get_project_root())
        .env("PATH", get_ffmpeg_path_env())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| format!("Failed to start upload worker: {}", e))?;

    // Stream stdout events
    let stdout = child.stdout.take();
    let app_clone = app.clone();
    if let Some(stdout) = stdout {
        std::thread::spawn(move || {
            let reader = BufReader::new(stdout);
            for line in reader.lines().flatten() {
                if let Ok(event) = serde_json::from_str::<serde_json::Value>(&line) {
                    let _ = app_clone.emit("cm_upload_event", &event);
                }
            }
        });
    }

    // Drain stderr
    let stderr = child.stderr.take();
    std::thread::spawn(move || {
        if let Some(stderr) = stderr {
            let reader = BufReader::new(stderr);
            for line in reader.lines().flatten() {
                eprintln!("[upload_worker] {}", line);
            }
        }
    });

    *guard = Some(child);
    Ok("Upload worker started".into())
}

/// Stop the upload worker
#[tauri::command]
fn cm_upload_stop(cm_upload_state: State<'_, CMUploadProcess>) -> Result<String, String> {
    let mut guard = cm_upload_state.0.lock().map_err(|e| e.to_string())?;
    if let Some(mut child) = guard.take() {
        child.kill().map_err(|e| format!("Failed to kill upload worker: {}", e))?;
        Ok("Upload worker stopped".into())
    } else {
        Ok("No upload worker was running".into())
    }
}

/// Check if upload worker is running
#[tauri::command]
fn cm_upload_is_running(cm_upload_state: State<'_, CMUploadProcess>) -> bool {
    let guard = cm_upload_state.0.lock().unwrap();
    guard.is_some()
}

// ---------------------------------------------------------------------------
// Telegram Bot commands
// ---------------------------------------------------------------------------

/// Start the Telegram bot (long-lived polling process)
#[tauri::command]
fn telegram_bot_start(
    app: tauri::AppHandle,
    tg_state: State<'_, TelegramBotProcess>,
    workspace_path: String,
) -> Result<String, String> {
    use std::io::{BufRead, BufReader};
    use std::process::Stdio;

    let mut guard = tg_state.0.lock().map_err(|e| e.to_string())?;
    if guard.is_some() {
        return Err("Telegram bot already running".into());
    }

    let mut child = Command::new("python")
        .args(["telegram_bot_api.py", "start", "--workspace-path", &workspace_path])
        .current_dir(get_project_root())
        .env("PATH", get_ffmpeg_path_env())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| format!("Failed to start Telegram bot: {}", e))?;

    let stdout = child.stdout.take();
    let app_clone = app.clone();
    if let Some(stdout) = stdout {
        std::thread::spawn(move || {
            let reader = BufReader::new(stdout);
            for line in reader.lines().flatten() {
                if let Ok(event) = serde_json::from_str::<serde_json::Value>(&line) {
                    let _ = app_clone.emit("telegram_bot_event", &event);
                }
            }
        });
    }

    let stderr = child.stderr.take();
    std::thread::spawn(move || {
        if let Some(stderr) = stderr {
            let reader = BufReader::new(stderr);
            for line in reader.lines().flatten() {
                eprintln!("[telegram_bot] {}", line);
            }
        }
    });

    *guard = Some(child);
    Ok("Telegram bot started".into())
}

/// Stop the Telegram bot
#[tauri::command]
fn telegram_bot_stop(tg_state: State<'_, TelegramBotProcess>) -> Result<String, String> {
    let mut guard = tg_state.0.lock().map_err(|e| e.to_string())?;
    if let Some(mut child) = guard.take() {
        child.kill().map_err(|e| format!("Failed to kill Telegram bot: {}", e))?;
        Ok("Telegram bot stopped".into())
    } else {
        Ok("No Telegram bot was running".into())
    }
}

/// Check if Telegram bot is running
#[tauri::command]
fn telegram_bot_is_running(tg_state: State<'_, TelegramBotProcess>) -> bool {
    let guard = tg_state.0.lock().unwrap();
    guard.is_some()
}

/// Generic upload command dispatcher — calls upload_api.py for one-shot commands
#[tauri::command]
async fn cm_upload_command(
    workspace_path: String,
    command: String,
    args: Option<String>,
) -> Result<serde_json::Value, String> {
    let mut cmd_args = vec![
        "upload_api.py".to_string(),
        command.clone(),
        "--workspace-path".to_string(),
        workspace_path,
    ];

    if let Some(args_str) = args {
        if let Ok(args_map) = serde_json::from_str::<serde_json::Map<String, serde_json::Value>>(&args_str) {
            for (key, value) in args_map {
                let val_str = match &value {
                    serde_json::Value::String(s) => s.clone(),
                    other => other.to_string().trim_matches('"').to_string(),
                };
                if !val_str.is_empty() {
                    cmd_args.push(format!("--{}", key));
                    cmd_args.push(val_str);
                }
            }
        }
    }

    let args_refs: Vec<&str> = cmd_args.iter().map(|s| s.as_str()).collect();

    let output = Command::new("python")
        .args(&args_refs)
        .current_dir(get_project_root())
        .env("PATH", get_ffmpeg_path_env())
        .output()
        .map_err(|e| format!("Failed to run upload command '{}': {}", command, e))?;

    let stdout = String::from_utf8_lossy(&output.stdout);
    let stderr = String::from_utf8_lossy(&output.stderr);

    if !stderr.is_empty() {
        eprintln!("[cm_upload:{}] stderr: {}", command, stderr);
    }

    parse_python_result(&stdout)
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_store::Builder::default().build())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_fs::init())
        .manage(PythonProcess(Mutex::new(None)))
        .manage(BatchProcess(Mutex::new(None)))
        .manage(HotkeyProcess(Mutex::new(None)))
        .manage(SFBatchProcess(Mutex::new(None)))
        .manage(CMUploadProcess(Mutex::new(None)))
        .manage(TelegramBotProcess(Mutex::new(None)))
        .manage(ResearchHotkeyProcess(Mutex::new(None)))
        .manage(ScheduledJobsProcess(Mutex::new(None)))
        .invoke_handler(tauri::generate_handler![
            start_live_chat,
            stop_live_chat,
            check_live_status,
            show_overlay,
            hide_overlay,
            list_audio_devices,
            editor_load_video,
            editor_add_webcam_region,
            editor_delete_webcam_region,
            editor_analyze,
            editor_preview_frame,
            editor_export,
            workspace_setup,
            workspace_get_paths,
            batch_start_watching,
            batch_stop_watching,
            batch_is_running,
            batch_get_jobs,
            batch_delete_job,
            batch_get_config,
            batch_set_webcam_regions,
            batch_set_analysis_config,
            batch_set_track_config,
            sf_analyze_session,
            sf_list_sessions,
            sf_get_clips,
            sf_export_clips,
            sf_delete_session,
            sf_start_hotkey_logger,
            sf_stop_hotkey_logger,
            sf_hotkey_is_running,
            sf_batch_start,
            sf_batch_stop,
            sf_batch_is_running,
            sf_batch_get_jobs,
            sf_batch_delete_job,
            show_in_folder,
            cm_command,
            cm_upload_start,
            cm_upload_stop,
            cm_upload_is_running,
            cm_upload_command,
            telegram_bot_start,
            telegram_bot_stop,
            telegram_bot_is_running,
            research_start_hotkey_logger,
            research_stop_hotkey_logger,
            research_hotkey_is_running,
            scheduled_jobs_start,
            scheduled_jobs_stop,
            scheduled_jobs_is_running,
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
