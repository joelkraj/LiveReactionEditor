import { useState, useEffect } from "react";
import { getSetting, saveSetting } from "../lib/store";
import { invoke } from "@tauri-apps/api/core";
import { emitTo } from "@tauri-apps/api/event";
import { open } from "@tauri-apps/plugin-dialog";

export default function SettingsView() {
    const [overlayOpacity, setOverlayOpacity] = useState(70);
    const [overlayPosition, setOverlayPosition] = useState("bottom-left");
    const [isOverlayVisible, setIsOverlayVisible] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [loading, setLoading] = useState(true);

    const [workspacePath, setWorkspacePath] = useState<string>("");
    const [workspaceStatus, setWorkspaceStatus] = useState<"not_configured" | "configured" | "initializing">("not_configured");
    const [workspacePaths, setWorkspacePaths] = useState<Record<string, string>>({});

    // Load settings on mount
    useEffect(() => {
        async function loadSettings() {
            try {
                const opacity = await getSetting("overlayOpacity", 70);
                const position = await getSetting("overlayPosition", "bottom-left");
                const wsPath = await getSetting<string>("workspacePath", "");
                setOverlayOpacity(opacity);
                setOverlayPosition(position);
                if (wsPath) {
                    setWorkspacePath(wsPath);
                    try {
                        const result = await invoke<{ success: boolean; paths: Record<string, string>; configured: boolean }>("workspace_get_paths", { basePath: wsPath });
                        if (result.configured) {
                            setWorkspaceStatus("configured");
                            setWorkspacePaths(result.paths);
                        }
                    } catch {
                        // workspace path saved but dirs don't exist yet
                    }
                }
            } catch (err) {
                console.error("Failed to load settings:", err);
                setError("Failed to load settings from store.");
            } finally {
                setLoading(false);
            }
        }
        loadSettings();
    }, []);

    const handleOpacityChange = (value: number) => {
        setOverlayOpacity(value);
        saveSetting("overlayOpacity", value);
        emitTo("overlay", "settings-changed", { opacity: value });
    };

    const handlePositionChange = (value: string) => {
        setOverlayPosition(value);
        saveSetting("overlayPosition", value);
        emitTo("overlay", "settings-changed", { position: value });
    };

    const toggleOverlay = async () => {
        try {
            if (isOverlayVisible) {
                await invoke("hide_overlay");
            } else {
                await invoke("show_overlay");
            }
            setIsOverlayVisible(!isOverlayVisible);
        } catch (err) {
            console.error("Failed to toggle overlay:", err);
        }
    };

    if (loading) {
        return <div style={{ color: "var(--text-secondary)" }}>Loading settings...</div>;
    }

    if (error) {
        return <div style={{ color: "#ff4d4d", padding: "1rem" }}>{error}</div>;
    }

    const handleSelectWorkspace = async () => {
        try {
            const selected = await open({ directory: true, multiple: false, title: "Select Workspace Folder" });
            if (selected) {
                setWorkspacePath(selected as string);
                await saveSetting("workspacePath", selected);
            }
        } catch (err) {
            console.error("Workspace folder selection error:", err);
        }
    };

    const handleInitializeWorkspace = async () => {
        if (!workspacePath) return;
        setWorkspaceStatus("initializing");
        try {
            const result = await invoke<{ success: boolean; paths: Record<string, string> }>("workspace_setup", { basePath: workspacePath });
            setWorkspacePaths(result.paths);
            setWorkspaceStatus("configured");
        } catch (err) {
            console.error("Workspace init error:", err);
            setError("Failed to initialize workspace.");
            setWorkspaceStatus("not_configured");
        }
    };

    return (
        <div className="settings-view">
            {/* Workspace */}
            <div className="card">
                <h2 className="card-title">Workspace</h2>
                <p style={{ color: "var(--text-secondary)", marginBottom: "0.75rem" }}>
                    Base folder for all v3 pipelines (batch automation, shorts factory, content manager).
                </p>
                <div style={{ display: "flex", gap: "0.5rem", alignItems: "center", marginBottom: "0.75rem" }}>
                    <input
                        type="text"
                        className="input-field"
                        value={workspacePath}
                        readOnly
                        placeholder="No workspace selected"
                        style={{ flex: 1 }}
                    />
                    <button className="btn btn-secondary" onClick={handleSelectWorkspace} style={{ whiteSpace: "nowrap" }}>
                        Browse
                    </button>
                </div>
                {workspacePath && workspaceStatus !== "configured" && (
                    <button
                        className="btn btn-primary"
                        onClick={handleInitializeWorkspace}
                        disabled={workspaceStatus === "initializing"}
                        style={{ marginBottom: "0.75rem" }}
                    >
                        {workspaceStatus === "initializing" ? "Initializing..." : "Initialize Workspace"}
                    </button>
                )}
                {workspaceStatus === "configured" && (
                    <div style={{ fontSize: "0.85rem", color: "var(--text-secondary)" }}>
                        <p style={{ color: "#4caf50", marginBottom: "0.5rem" }}>Workspace configured</p>
                        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.25rem 1rem" }}>
                            {Object.entries(workspacePaths)
                                .filter(([key]) => key !== "base")
                                .map(([key]) => (
                                    <span key={key} style={{ fontFamily: "monospace", fontSize: "0.75rem" }}>{key}/</span>
                                ))}
                        </div>
                    </div>
                )}
            </div>

            {/* Account */}
            <div className="card">
                <h2 className="card-title">Account</h2>
                <p style={{ color: "var(--text-secondary)" }}>user@example.com</p>
                <div className="divider" />
                <button className="btn btn-secondary">Sign Out</button>
            </div>

            {/* Overlay Settings */}
            <div className="card">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
                    <h2 className="card-title" style={{ margin: 0 }}>Overlay Settings</h2>
                    <button
                        className={`btn ${isOverlayVisible ? 'btn-secondary' : 'btn-primary'}`}
                        onClick={toggleOverlay}
                        style={{ padding: "0.4rem 0.8rem", fontSize: "0.85rem" }}
                    >
                        {isOverlayVisible ? "Hide Preview" : "Show Preview"}
                    </button>
                </div>
                <div className="slider-group">
                    <div className="slider-header">
                        <span className="slider-label">Overlay Opacity</span>
                        <span className="slider-value">{overlayOpacity}%</span>
                    </div>
                    <input
                        type="range"
                        className="slider"
                        min={20}
                        max={100}
                        value={overlayOpacity}
                        onChange={(e) => handleOpacityChange(Number(e.target.value))}
                    />
                </div>
                <div className="input-group">
                    <label className="input-label">Default Position</label>
                    <select
                        className="input-field select-field"
                        value={overlayPosition}
                        onChange={(e) => handlePositionChange(e.target.value)}
                    >
                        <option value="top-left">Top Left</option>
                        <option value="top-right">Top Right</option>
                        <option value="bottom-left">Bottom Left</option>
                        <option value="bottom-right">Bottom Right</option>
                    </select>
                </div>
            </div>

            {/* Hotkeys */}
            <div className="card">
                <h2 className="card-title">Global Hotkeys</h2>
                <div className="grid-2">
                    <span style={{ color: "var(--text-secondary)" }}>Toggle Live Chat</span>
                    <span>Ctrl + Shift + L</span>
                </div>
                <div className="divider" />
                <div className="grid-2">
                    <span style={{ color: "var(--text-secondary)" }}>Toggle Overlay</span>
                    <span>Ctrl + Shift + O</span>
                </div>
            </div>

            {/* About */}
            <div className="card">
                <h2 className="card-title">About</h2>
                <p style={{ color: "var(--text-secondary)" }}>Live Reaction Editor v0.1.0</p>
            </div>
        </div>
    );
}
