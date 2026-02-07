import { useState, useEffect } from "react";
import { getSetting, saveSetting } from "../lib/store";
import { invoke } from "@tauri-apps/api/core";
import { emitTo } from "@tauri-apps/api/event";

export default function SettingsView() {
    const [overlayOpacity, setOverlayOpacity] = useState(70);
    const [overlayPosition, setOverlayPosition] = useState("bottom-left");
    const [isOverlayVisible, setIsOverlayVisible] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [loading, setLoading] = useState(true);

    // Load settings on mount
    useEffect(() => {
        async function loadSettings() {
            try {
                const opacity = await getSetting("overlayOpacity", 70);
                const position = await getSetting("overlayPosition", "bottom-left");
                setOverlayOpacity(opacity);
                setOverlayPosition(position);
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

    return (
        <div className="settings-view">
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
