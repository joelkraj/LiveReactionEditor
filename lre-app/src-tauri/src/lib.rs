use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::path::PathBuf;
use std::fs::File;
use tauri::{Emitter, Manager, State, Window};

/// Holds the Python backend process
struct PythonProcess(Mutex<Option<Child>>);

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

    // Redirect stdout/stderr to log file for diagnostics
    let log_path = get_project_root().join("temp").join("live_chat.log");
    let log_file = File::create(&log_path)
        .map_err(|e| format!("Failed to create log file: {}", e))?;
    let stderr_file = log_file.try_clone()
        .map_err(|e| format!("Failed to clone log handle: {}", e))?;

    // Spawn Python backend with output captured to log file
    let child = Command::new("python")
        .args(&args)
        .current_dir(get_project_root())
        .stdout(Stdio::from(log_file))
        .stderr(Stdio::from(stderr_file))
        .spawn()
        .map_err(|e| format!("Failed to start Python: {}", e))?;

    *process_guard = Some(child);
    Ok(format!("Live chat started. Log: {}", log_path.display()))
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
    let mut process_guard = process_state.0.lock().unwrap();
    if let Some(ref mut child) = *process_guard {
        // Check if process actually exited (crashed)
        match child.try_wait() {
            Ok(Some(_status)) => {
                // Process has exited — clean up
                *process_guard = None;
                false
            }
            Ok(None) => true,   // Still running
            Err(_) => true,     // Can't check, assume running
        }
    } else {
        false
    }
}

/// Read the live chat backend log file (last N bytes)
#[tauri::command]
fn read_live_log() -> Result<String, String> {
    let log_path = get_project_root().join("temp").join("live_chat.log");
    if !log_path.exists() {
        return Ok("No log file yet. Start the live chat first.".into());
    }
    let contents = std::fs::read_to_string(&log_path)
        .map_err(|e| format!("Failed to read log: {}", e))?;
    // Return last 4KB to avoid sending huge logs
    let tail = if contents.len() > 4096 {
        &contents[contents.len() - 4096..]
    } else {
        &contents
    };
    Ok(tail.to_string())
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

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_store::Builder::default().build())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_fs::init())
        .manage(PythonProcess(Mutex::new(None)))
        .invoke_handler(tauri::generate_handler![
            start_live_chat,
            stop_live_chat,
            check_live_status,
            read_live_log,
            show_overlay,
            hide_overlay,
            list_audio_devices,
            editor_load_video,
            editor_add_webcam_region,
            editor_delete_webcam_region,
            editor_analyze,
            editor_preview_frame,
            editor_export,
            show_in_folder,
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
