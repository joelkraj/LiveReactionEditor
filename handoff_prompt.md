# Handoff: Fix Tauri v2 Video Loading (ERR_CONNECTION_REFUSED)

## Current Status
- **Goal**: Load a local video file (mp4) in the React Frontend using Tauri v2.
- **Error**: `net::ERR_CONNECTION_REFUSED` when accessing `http://asset.localhost/C%3A%5CUsers...`.
- **Backend**: Python sidecar (`editor_api.py`) is **VERIFIED** and working (tested via manual script `verify_zoom_export.py`).
- **Frontend**: Shows "Dismiss" error banner immediately upon file selection.

## Recent Changes Made
1.  **Dependencies**: Added `tauri-plugin-fs = "2"` to `src-tauri/Cargo.toml`.
2.  **Initialization**: Registered `.plugin(tauri_plugin_fs::init())` in `src-tauri/src/lib.rs`.
3.  **Permissions**: Updated `src-tauri/capabilities/default.json` with:
    ```json
    "fs:default",
    {
      "identifier": "fs:allow-read",
      "allow": [{ "path": "$HOME/**" }, { "path": "C:\\Users\\**" }]
    }
    ```
4.  **Logic**: Progressive Zoom & Export logic is complete and tested.

## Suspected Issues (Next Steps)
1.  **CSP (Content Security Policy)**: `tauri.conf.json` has `security: { csp: null }`. It likely needs to explicitly allow `asset:` or `http://asset.localhost` `video-src`.
2.  **Protocol Configuration**: Tauri v2 changes how assets are served. `tauri-plugin-fs` might not automatically enable the `http://asset.localhost` protocol without explicit configuration or a different plugin (e.g., `tauri-plugin-localhost`).
3.  **Rebuild Loop**: Ensure `cargo` actually recompiled the new dependencies. The user report "app is not opening" suggests a potential build failure or zombie process.

## Prompt for Next Agent
"I am debugging a generic Tauri v2 + React video editor.
The Python backend works (verified independently).
The Issue: The frontend cannot play videos. `video.src` is set to `http://asset.localhost/...` but fails with `ERR_CONNECTION_REFUSED`.
We have already added `tauri-plugin-fs` and set recursive read permissions in `capabilities`.
Please investigate:
1. `tauri.conf.json` Content Security Policy (CSP).
2. Explicit `protocol` permissions for `asset` scope.
3. Why the local asset server isn't starting."
