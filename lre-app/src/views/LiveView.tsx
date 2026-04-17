import { useState, useEffect, useRef } from "react";
import { invoke } from "@tauri-apps/api/core";

interface AudioDevice {
    id: string;
    name: string;
    sample_rate?: number;
    channels?: number;
    is_loopback?: boolean;
}

interface PlatformInfo {
    os: string;
    default_mic_dindex: number;
    default_output_dindex: number;
    requires_setup: boolean;
    setup_message?: string;
    setup_url?: string;
}

interface DeviceList {
    mic_devices: AudioDevice[];
    desktop_devices: AudioDevice[];
    all_devices: AudioDevice[];
    platform_info?: PlatformInfo;
}

export default function LiveView() {
    const [micDevices, setMicDevices] = useState<AudioDevice[]>([]);
    const [desktopDevices, setDesktopDevices] = useState<AudioDevice[]>([]);
    const [micDevice, setMicDevice] = useState("");
    const [desktopDevice, setDesktopDevice] = useState("");
    const [youtubeUrl, setYoutubeUrl] = useState("");
    const [streamContext, setStreamContext] = useState("");
    const [extraContextExpanded, setExtraContextExpanded] = useState(false);
    const [youtubeTitle, setYoutubeTitle] = useState("");
    const [youtubeFetching, setYoutubeFetching] = useState(false);
    const [contextSent, setContextSent] = useState(false);
    const [deviceError, setDeviceError] = useState("");
    const [platformInfo, setPlatformInfo] = useState<PlatformInfo | null>(null);

    // Chat Style state (0.0-1.0 normalized values)
    const [chatStyle, setChatStyle] = useState({
        frequency: 0.5,
        energy: 0.5,
        roast_level: 0.5,
        questions: 0.5,
        confusion: 0.5,
        spam_bursts: 0.5,
        callbacks: 0.5,
    });
    const [chatStylePreset, setChatStylePreset] = useState("Normal");
    const [chatStyleExpanded, setChatStyleExpanded] = useState(false);

    // Preset definitions
    const PRESETS: Record<string, typeof chatStyle> = {
        Chill: { frequency: 0.20, energy: 0.20, roast_level: 0.15, questions: 0.20, confusion: 0.00, spam_bursts: 0.00, callbacks: 0.00 },
        Normal: { frequency: 0.50, energy: 0.50, roast_level: 0.50, questions: 0.50, confusion: 0.50, spam_bursts: 0.50, callbacks: 0.50 },
        Chaotic: { frequency: 0.90, energy: 0.95, roast_level: 0.50, questions: 0.80, confusion: 1.00, spam_bursts: 1.00, callbacks: 1.00 },
        "Roast Me": { frequency: 0.85, energy: 0.90, roast_level: 1.00, questions: 0.80, confusion: 0.80, spam_bursts: 0.80, callbacks: 0.50 },
    };

    // Persist isRunning in localStorage so tab switching doesn't reset it
    // We don't default to true from localStorage anymore to avoid "ghost" running state on fresh launch
    const [isRunning, setIsRunning] = useState(false);
    const [statusMessage, setStatusMessage] = useState("");
    const [wsConnected, setWsConnected] = useState(false);

    // Live Whisper transcript preview
    const [liveTranscript, setLiveTranscript] = useState({ mic: "", desktop: "" });
    // Real-time audio levels (0.0 - 1.0 range for display)
    const [audioLevels, setAudioLevels] = useState({ mic: 0, desktop: 0 });
    // Backend log viewer
    const [showLog, setShowLog] = useState(false);
    const [logContent, setLogContent] = useState("");
    
    // WebSocket ref for sending context updates
    const wsRef = useRef<WebSocket | null>(null);

    // Update localStorage when isRunning changes
    useEffect(() => {
        localStorage.setItem("lre_is_running", isRunning ? "true" : "false");
    }, [isRunning]);

    // Persist chat style expanded state
    useEffect(() => {
        localStorage.setItem("lre_chat_style_expanded", chatStyleExpanded ? "true" : "false");
    }, [chatStyleExpanded]);

    // Load audio devices on mount and check status
    useEffect(() => {
        loadDevices();
        checkRunningStatus();
        
        // Load persisted chat style
        const savedStyle = localStorage.getItem("lre_chat_style");
        if (savedStyle) {
            try {
                const parsed = JSON.parse(savedStyle);
                setChatStyle(parsed);
                // Detect preset
                const matchedPreset = Object.entries(PRESETS).find(([, values]) =>
                    Object.entries(values).every(([k, v]) => Math.abs(parsed[k] - v) < 0.01)
                );
                setChatStylePreset(matchedPreset ? matchedPreset[0] : "Custom");
            } catch { /* ignore parse errors */ }
        }
        
        // Load expanded state
        const savedExpanded = localStorage.getItem("lre_chat_style_expanded");
        if (savedExpanded === "true") setChatStyleExpanded(true);
    }, []);

    const checkRunningStatus = async () => {
        try {
            const running = await invoke<boolean>("check_live_status");
            if (isRunning && !running) {
                // Process crashed — auto-fetch log
                setStatusMessage("⚠️ Backend process crashed! Check the log below.");
                fetchLog();
                setShowLog(true);
            }
            setIsRunning(running);
        } catch (error) {
            console.error("Status check error:", error);
        }
    };

    // Poll for process crashes while running
    useEffect(() => {
        if (!isRunning) return;
        const interval = setInterval(checkRunningStatus, 3000);
        return () => clearInterval(interval);
    }, [isRunning]);

    const fetchLog = async () => {
        try {
            const log = await invoke<string>("read_live_log");
            setLogContent(log);
        } catch (e) {
            setLogContent(`Failed to read log: ${e}`);
        }
    };

    // WebSocket connection for status and live transcript
    useEffect(() => {
        if (!isRunning) {
            setWsConnected(false);
            setLiveTranscript({ mic: "", desktop: "" });
            return;
        }

        let ws: WebSocket | null = null;
        let reconnectTimeout: number;

        const connect = () => {
            ws = new WebSocket("ws://127.0.0.1:8765");
            wsRef.current = ws;

            ws.onopen = () => {
                setWsConnected(true);
                setStatusMessage("Live chat running! Overlay is open.");
            };

            ws.onmessage = (event) => {
                try {
                    const data = JSON.parse(event.data);
                    // Update live transcript if message contains transcript info
                    if (data.type === "transcript") {
                        setLiveTranscript({
                            mic: data.mic || "",
                            desktop: data.desktop || "",
                        });
                        // Update audio levels (RMS 0-0.3 mapped to 0-100%)
                        setAudioLevels({
                            mic: Math.min(1, (data.mic_rms || 0) / 0.3),
                            desktop: Math.min(1, (data.desktop_rms || 0) / 0.3),
                        });
                    }
                } catch {
                    // Ignore non-JSON messages
                }
            };

            ws.onerror = () => {
                setWsConnected(false);
            };

            ws.onclose = () => {
                setWsConnected(false);
                // Reconnect after 2 seconds if still running
                if (isRunning) {
                    reconnectTimeout = window.setTimeout(connect, 2000);
                }
            };
        };

        connect();

        return () => {
            if (ws) ws.close();
            if (reconnectTimeout) clearTimeout(reconnectTimeout);
        };
    }, [isRunning]);

    // Auto-fetch YouTube title when URL changes
    useEffect(() => {
        const fetchYoutubeTitle = async () => {
            if (!youtubeUrl) {
                setYoutubeTitle("");
                return;
            }
            
            // Check if it's a valid YouTube URL
            const ytMatch = youtubeUrl.match(/(?:youtube\.com\/watch\?v=|youtu\.be\/)([^&\s]+)/);
            if (!ytMatch) {
                setYoutubeTitle("");
                return;
            }
            
            const videoId = ytMatch[1];
            setYoutubeFetching(true);
            
            try {
                // Use noembed.com for free metadata fetch (no API key needed)
                const response = await fetch(`https://noembed.com/embed?url=https://www.youtube.com/watch?v=${videoId}`);
                const data = await response.json();
                if (data.title) {
                    setYoutubeTitle(data.title);
                } else {
                    setYoutubeTitle("");
                }
            } catch (error) {
                console.error("Failed to fetch YouTube title:", error);
                setYoutubeTitle("");
            } finally {
                setYoutubeFetching(false);
            }
        };
        
        // Debounce the fetch
        const timeoutId = setTimeout(fetchYoutubeTitle, 500);
        return () => clearTimeout(timeoutId);
    }, [youtubeUrl]);

    // Send context update to backend via WebSocket
    const handleSendContext = () => {
        if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
            wsRef.current.send(JSON.stringify({
                type: "context_update",
                extra_context: streamContext,
                youtube_url: youtubeUrl,
                youtube_title: youtubeTitle
            }));
            setContextSent(true);
        }
    };

    // Clear context
    const handleClearContext = () => {
        if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
            wsRef.current.send(JSON.stringify({
                type: "context_update",
                extra_context: "",
                youtube_url: "",
                youtube_title: ""
            }));
        }
        setStreamContext("");
        setYoutubeUrl("");
        setYoutubeTitle("");
        setContextSent(false);
    };

    // Send chat style update to backend via WebSocket
    const sendChatStyleUpdate = (style: typeof chatStyle) => {
        if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
            wsRef.current.send(JSON.stringify({
                type: "chat_style_update",
                ...style
            }));
        }
        // Persist to localStorage
        localStorage.setItem("lre_chat_style", JSON.stringify(style));
    };

    const loadDevices = async () => {
        try {
            setDeviceError("");
            const result = await invoke<DeviceList>("list_audio_devices");

            setMicDevices(result.mic_devices || []);
            setDesktopDevices(result.desktop_devices || []);
            setPlatformInfo(result.platform_info || null);

            // Handle platform-specific setup requirements (macOS)
            if (result.platform_info?.requires_setup) {
                const msg = result.platform_info.setup_message || "Setup required";
                const url = result.platform_info.setup_url;
                setDeviceError(`${msg} ${url ? `(See ${url})` : ""}`);
            }

            // Auto-select defaults based on system default device indices
            if (result.platform_info) {
                // Mic default
                const defaultMic = result.mic_devices?.find(
                    d => d.id === String(result.platform_info!.default_mic_dindex)
                );
                if (defaultMic) {
                    setMicDevice(defaultMic.id);
                } else if (result.mic_devices?.length > 0) {
                    setMicDevice(result.mic_devices[0].id);
                }

                // Desktop default - prefer CABLE Output for VB-Cable users
                const cableOutput = result.desktop_devices?.find(
                    (d: AudioDevice) => d.name.toLowerCase().includes("cable output")
                );
                if (cableOutput) {
                    setDesktopDevice(cableOutput.id);
                } else if (result.desktop_devices?.length > 0) {
                    setDesktopDevice(result.desktop_devices[0].id);
                }
            } else {
                // Fallback - prefer CABLE Output for desktop
                if (result.mic_devices?.length > 0) setMicDevice(result.mic_devices[0].id);
                const cableOutputFallback = result.desktop_devices?.find(
                    (d: AudioDevice) => d.name.toLowerCase().includes("cable output")
                );
                if (cableOutputFallback) {
                    setDesktopDevice(cableOutputFallback.id);
                } else if (result.desktop_devices?.length > 0) {
                    setDesktopDevice(result.desktop_devices[0].id);
                }
            }

        } catch (error) {
            setDeviceError(`Failed to load devices: ${error}`);
            console.error("Device loading error:", error);
        }
    };

    const handleStart = async () => {
        try {
            setStatusMessage("Starting...");
            const selectedMic = micDevices.find(d => d.id === micDevice);
            const selectedDesktop = desktopDevices.find(d => d.id === desktopDevice);

            await invoke("start_live_chat", {
                micDevice: selectedMic?.name || "",
                desktopDevice: selectedDesktop?.name || "",
                extraContext: streamContext || "",
                youtubeUrl: youtubeUrl || "",
            });

            // Show the transparent overlay window
            await invoke("show_overlay");

            setIsRunning(true);
            setStatusMessage("Live chat running! Overlay opened.");
        } catch (error) {
            setStatusMessage(`Error: ${error}`);
            console.error("Start error:", error);
        }
    };

    const handleStop = async () => {
        try {
            setStatusMessage("Stopping...");
            await invoke("stop_live_chat");

            // Hide the overlay window
            try {
                await invoke("hide_overlay");
            } catch {
                // Overlay might already be closed
            }

            setIsRunning(false);
            setLiveTranscript({ mic: "", desktop: "" });
            setStatusMessage("Stopped.");
        } catch (error) {
            console.error("Stop error:", error);
            // Even if backend fails (e.g. already stopped), reset UI state
            setIsRunning(false);
            setLiveTranscript({ mic: "", desktop: "" });
            setStatusMessage("Stopped (Force reset).");
        }
    };

    return (
        <div className="live-view">
            {/* Platform Setup Warning */}
            {platformInfo?.requires_setup && (
                <div style={{
                    marginBottom: "1rem",
                    padding: "1rem",
                    background: "rgba(255, 193, 7, 0.1)",
                    border: "1px solid #ffc107",
                    borderRadius: "8px",
                    color: "#ffc107"
                }}>
                    <strong>⚠️ Audio Setup Required:</strong> {platformInfo.setup_message}
                    {platformInfo.setup_url && (
                        <div style={{ marginTop: "0.5rem" }}>
                            <a href={platformInfo.setup_url} target="_blank" rel="noopener noreferrer" style={{ color: "var(--accent-primary)" }}>
                                Download/Setup Guide
                            </a>
                        </div>
                    )}
                </div>
            )}

            {/* Audio Devices */}
            <div className="card">
                <h2 className="card-title">Audio Devices</h2>
                <div className="grid-2">
                    <div className="input-group">
                        <label className="input-label">Microphone</label>
                        <select
                            className="input-field select-field"
                            value={micDevice}
                            onChange={(e) => setMicDevice(e.target.value)}
                        >
                            {micDevices.map((d: AudioDevice) => (
                                <option key={d.id} value={d.id}>
                                    {d.name}
                                </option>
                            ))}
                        </select>
                    </div>
                    <div className="input-group">
                        <label className="input-label">Desktop Audio</label>
                        {(() => {
                            // Check if recommended device (CABLE Output) exists
                            const hasRecommended = desktopDevices.some(
                                (d: AudioDevice) => d.name.toLowerCase().includes("cable output")
                            );
                            
                            return (
                                <>
                                    <select
                                        className="input-field select-field"
                                        value={desktopDevice}
                                        onChange={(e) => setDesktopDevice(e.target.value)}
                                    >
                                        {desktopDevices.map((d: AudioDevice) => {
                                            const isRecommended = d.name.toLowerCase().includes("cable output");
                                            return (
                                                <option key={d.id} value={d.id}>
                                                    {isRecommended ? `★ ${d.name} (Recommended)` : d.name}
                                                </option>
                                            );
                                        })}
                                    </select>
                                    {!hasRecommended && (
                                        <p style={{ fontSize: "0.7rem", color: "#f59e0b", marginTop: "0.25rem" }}>
                                            ⚠️ VB-Cable not detected. Install it for best desktop audio capture.
                                        </p>
                                    )}
                                </>
                            );
                        })()}
                        <p style={{ fontSize: "0.7rem", color: "var(--text-secondary)", marginTop: "0.25rem" }}>
                            {platformInfo?.os === "macos" ? (
                                <>
                                    📦 Need desktop audio? Install{" "}
                                    <a href="https://existential.audio/blackhole/" target="_blank" style={{ color: "#90caf9" }}>
                                        BlackHole
                                    </a>
                                    {" "}and see the{" "}
                                    <a href="#setup" style={{ color: "#90caf9" }}>setup guide</a>
                                </>
                            ) : (
                                <>
                                    📦 Need desktop audio? Install{" "}
                                    <a href="https://vb-audio.com/Cable/" target="_blank" style={{ color: "#90caf9" }}>
                                        VB-Cable
                                    </a>
                                    {" "}and see the{" "}
                                    <a href="#setup" style={{ color: "#90caf9" }}>setup guide</a>
                                </>
                            )}
                        </p>
                    </div>
                    {deviceError && (
                        <p style={{ color: "#ff6b6b", marginTop: "0.5rem" }}>{deviceError}</p>
                    )}
                    <button className="btn btn-secondary" onClick={loadDevices} style={{ marginTop: "0.5rem" }}>
                        🔄 Refresh Devices
                    </button>
                </div>

                {/* Live Whisper Transcript Preview */}
                {isRunning && (
                    <div style={{
                        marginTop: "1rem",
                        padding: "0.75rem",
                        background: "var(--bg-tertiary)",
                        borderRadius: "8px",
                        fontSize: "0.85rem",
                        border: wsConnected ? "1px solid rgba(0, 255, 0, 0.2)" : "1px solid rgba(255, 0, 0, 0.2)"
                    }}>
                        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "0.5rem" }}>
                            <span style={{ color: "var(--text-secondary)", fontSize: "0.7rem", textTransform: "uppercase", letterSpacing: "1px" }}>
                                📡 Live Transcript Preview
                            </span>
                            <span style={{
                                color: wsConnected ? "#4ade80" : "#fb7185",
                                fontSize: "0.7rem",
                                display: "flex",
                                alignItems: "center",
                                gap: "4px"
                            }}>
                                <span style={{
                                    width: "6px",
                                    height: "6px",
                                    borderRadius: "50%",
                                    background: wsConnected ? "#4ade80" : "#fb7185",
                                    display: "inline-block"
                                }}></span>
                                {wsConnected ? "Connected" : "Disconnected"}
                            </span>
                        </div>
                        <div style={{ marginBottom: "0.5rem" }}>
                            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginBottom: "0.25rem" }}>
                                <strong style={{ color: "var(--text-secondary)", minWidth: "70px" }}>🎤 Mic</strong>
                                <div style={{
                                    flex: 1, height: "6px", background: "rgba(255,255,255,0.1)",
                                    borderRadius: "3px", overflow: "hidden"
                                }}>
                                    <div style={{
                                        width: `${audioLevels.mic * 100}%`,
                                        height: "100%",
                                        background: audioLevels.mic > 0.6 ? "#ef4444" : audioLevels.mic > 0.2 ? "#4ade80" : "#3b82f6",
                                        borderRadius: "3px",
                                        transition: "width 0.1s, background 0.3s"
                                    }} />
                                </div>
                                <span style={{ fontSize: "0.65rem", color: "var(--text-secondary)", minWidth: "32px", textAlign: "right" }}>
                                    {audioLevels.mic > 0.01 ? `${Math.round(audioLevels.mic * 100)}%` : "—"}
                                </span>
                            </div>
                            <div style={{ color: "var(--text-primary)", fontSize: "0.8rem", marginLeft: "70px", paddingLeft: "0.5rem" }}>
                                {liveTranscript.mic || <span style={{ opacity: 0.4, fontStyle: "italic" }}>{audioLevels.mic > 0.01 ? "(hearing audio, transcribing...)" : "(no mic signal)"}</span>}
                            </div>
                        </div>
                        <div>
                            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginBottom: "0.25rem" }}>
                                <strong style={{ color: "var(--text-secondary)", minWidth: "70px" }}>🖥️ Desktop</strong>
                                <div style={{
                                    flex: 1, height: "6px", background: "rgba(255,255,255,0.1)",
                                    borderRadius: "3px", overflow: "hidden"
                                }}>
                                    <div style={{
                                        width: `${audioLevels.desktop * 100}%`,
                                        height: "100%",
                                        background: audioLevels.desktop > 0.6 ? "#ef4444" : audioLevels.desktop > 0.2 ? "#4ade80" : "#3b82f6",
                                        borderRadius: "3px",
                                        transition: "width 0.1s, background 0.3s"
                                    }} />
                                </div>
                                <span style={{ fontSize: "0.65rem", color: "var(--text-secondary)", minWidth: "32px", textAlign: "right" }}>
                                    {audioLevels.desktop > 0.01 ? `${Math.round(audioLevels.desktop * 100)}%` : "—"}
                                </span>
                            </div>
                            <div style={{ color: "var(--text-primary)", fontSize: "0.8rem", marginLeft: "70px", paddingLeft: "0.5rem" }}>
                                {liveTranscript.desktop || <span style={{ opacity: 0.4, fontStyle: "italic" }}>{audioLevels.desktop > 0.01 ? "(hearing audio, transcribing...)" : "(no desktop signal)"}</span>}
                            </div>
                        </div>
                    </div>
                )}
            </div>

            {/* Status Message */}
            {statusMessage && (
                <div className="card" style={{ background: isRunning ? "#1a3a1a" : statusMessage.includes("crashed") ? "#3a1a1a" : "#1a2a3a" }}>
                    <p style={{ margin: 0 }}>{statusMessage}</p>
                </div>
            )}

            {/* Backend Log Viewer */}
            <div style={{ display: "flex", gap: "0.5rem", marginBottom: showLog ? 0 : undefined }}>
                <button
                    className="btn btn-secondary"
                    onClick={() => { fetchLog(); setShowLog(!showLog); }}
                    style={{ fontSize: "0.75rem", padding: "0.3rem 0.6rem" }}
                >
                    {showLog ? "Hide Log" : "View Backend Log"}
                </button>
                {showLog && (
                    <button
                        className="btn btn-secondary"
                        onClick={fetchLog}
                        style={{ fontSize: "0.75rem", padding: "0.3rem 0.6rem" }}
                    >
                        Refresh
                    </button>
                )}
            </div>
            {showLog && (
                <div className="card" style={{ background: "#0d1117", maxHeight: "200px", overflow: "auto" }}>
                    <pre style={{
                        margin: 0, fontSize: "0.7rem", color: "#c9d1d9",
                        whiteSpace: "pre-wrap", wordBreak: "break-all", fontFamily: "monospace"
                    }}>
                        {logContent || "No log output yet."}
                    </pre>
                </div>
            )}

            {/* WebSocket Status */}
            {isRunning && (
                <div className="card" style={{
                    display: "flex",
                    alignItems: "center",
                    gap: "0.5rem",
                    background: wsConnected ? "#1a3a1a" : "#3a1a1a"
                }}>
                    <span style={{
                        width: "10px",
                        height: "10px",
                        borderRadius: "50%",
                        background: wsConnected ? "#4caf50" : "#f44336"
                    }} />
                    <span>{wsConnected ? "OBS Overlay Connected" : "Waiting for overlay connection..."}</span>
                    <a
                        href="http://localhost:8080/overlay"
                        target="_blank"
                        style={{ marginLeft: "auto", color: "#90caf9" }}
                    >
                        Open Overlay
                    </a>
                </div>
            )}
            {/* Extra Context - Collapsible */}
            <div className="card">
                <button
                    onClick={() => setExtraContextExpanded(!extraContextExpanded)}
                    style={{
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        width: "100%",
                        background: "none",
                        border: "none",
                        padding: 0,
                        cursor: "pointer",
                        color: "var(--text-primary)"
                    }}
                >
                    <h2 className="card-title" style={{ margin: 0 }}>
                        Extra Context (Optional)
                    </h2>
                    <span style={{ 
                        fontSize: "1.2rem",
                        transition: "transform 0.2s",
                        transform: extraContextExpanded ? "rotate(180deg)" : "rotate(0deg)"
                    }}>
                        ▼
                    </span>
                </button>
                
                {!extraContextExpanded && (
                    <p style={{ 
                        margin: "0.5rem 0 0 0", 
                        fontSize: "0.8rem", 
                        color: "var(--text-secondary)" 
                    }}>
                        Add YouTube URL, transcript, or stream context for smarter chat
                    </p>
                )}

                {extraContextExpanded && (
                    <div style={{ marginTop: "1rem" }}>
                        {/* Stream Context */}
                        <div className="input-group">
                            <label className="input-label">Stream Context</label>
                            <textarea
                                className="input-field"
                                placeholder="Give chat added context of news situations, people, drama, situational awareness etc about what reaction content is about. e.g. 'Reacting to Twitter drama about a celebrity feud'"
                                rows={2}
                                value={streamContext}
                                onChange={(e) => setStreamContext(e.target.value)}
                            />
                        </div>

                        {/* YouTube URL */}
                        <div className="input-group">
                            <label className="input-label">YouTube URL</label>
                            <input
                                type="text"
                                className="input-field"
                                placeholder="https://youtube.com/watch?v=..."
                                value={youtubeUrl}
                                onChange={(e) => setYoutubeUrl(e.target.value)}
                            />
                            <div style={{ 
                                display: "flex", 
                                alignItems: "center", 
                                gap: "0.5rem",
                                marginTop: "0.25rem",
                                fontSize: "0.75rem"
                            }}>
                                {youtubeFetching && (
                                    <span style={{ color: "var(--text-secondary)" }}>Fetching...</span>
                                )}
                                {youtubeTitle && !youtubeFetching && (
                                    <>
                                        <span style={{ color: "#4ade80", fontSize: "1rem" }}>✓</span>
                                        <span style={{ color: "#4ade80" }}>{youtubeTitle}</span>
                                    </>
                                )}
                                {!youtubeTitle && !youtubeFetching && (
                                    <span style={{ color: "var(--text-secondary)" }}>
                                        Auto-fetches video title for context
                                    </span>
                                )}
                            </div>
                        </div>

                        {/* Send/Clear Context Button */}
                        <div style={{ marginTop: "1rem" }}>
                            {!contextSent ? (
                                <button 
                                    className="btn btn-full"
                                    onClick={handleSendContext}
                                    disabled={!isRunning || !wsConnected}
                                    style={{ 
                                        background: (!streamContext && !youtubeUrl) ? "#666" : "#ef4444",
                                        opacity: (!isRunning || !wsConnected) ? 0.5 : 1
                                    }}
                                >
                                    📤 Send Context
                                </button>
                            ) : (
                                <button 
                                    className="btn btn-full"
                                    onClick={handleClearContext}
                                    style={{ background: "#22c55e" }}
                                >
                                    ✓ Context Added (Clear Context)
                                </button>
                            )}
                            {!isRunning && (
                                <p style={{ fontSize: "0.7rem", color: "var(--text-secondary)", marginTop: "0.25rem", textAlign: "center" }}>
                                    Start live chat first to send context
                                </p>
                            )}
                        </div>

                    </div>
                )}
            </div>

            {/* Chat Style (Advanced) - Collapsible */}
            <div className="card">
                <button
                    onClick={() => setChatStyleExpanded(!chatStyleExpanded)}
                    style={{
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        width: "100%",
                        background: "none",
                        border: "none",
                        padding: 0,
                        cursor: "pointer",
                        color: "var(--text-primary)"
                    }}
                >
                    <h2 className="card-title" style={{ margin: 0 }}>
                        Chat Style (Advanced)
                    </h2>
                    <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                        <span style={{ fontSize: "0.8rem", color: "var(--text-secondary)" }}>
                            Preset: {chatStylePreset}
                        </span>
                        <span style={{ fontSize: "1.2rem" }}>
                            {chatStyleExpanded ? "▼" : "▶"}
                        </span>
                    </div>
                </button>

                {chatStyleExpanded && (
                    <div style={{ marginTop: "1rem" }}>
                        {/* Preset Buttons */}
                        <div style={{ display: "flex", gap: "0.5rem", marginBottom: "1rem", flexWrap: "wrap" }}>
                            {Object.keys(PRESETS).map((presetName) => (
                                <button
                                    key={presetName}
                                    className={`btn ${chatStylePreset === presetName ? "btn-primary" : "btn-secondary"}`}
                                    style={{ flex: 1, minWidth: "70px", fontSize: "0.8rem", padding: "0.4rem 0.6rem" }}
                                    onClick={() => {
                                        setChatStyle(PRESETS[presetName]);
                                        setChatStylePreset(presetName);
                                        sendChatStyleUpdate(PRESETS[presetName]);
                                    }}
                                >
                                    {presetName}
                                </button>
                            ))}
                        </div>

                        {/* Sliders */}
                        {[
                            { key: "frequency", name: "Frequency", left: "Sparse", right: "Constant", tooltip: "How often chat messages appear." },
                            { key: "energy", name: "Energy", left: "Calm", right: "Hype", tooltip: "How hype and animated messages feel." },
                            { key: "roast_level", name: "Roast Level", left: "Supportive", right: "Savage", tooltip: "How hard chat goes at you." },
                            { key: "questions", name: "Questions", left: "Rare", right: "Curious", tooltip: "How often chat asks you things." },
                            { key: "confusion", name: "Confusion", left: "Accurate", right: "Unhinged", tooltip: "How often chat misreads the situation (on purpose)." },
                            { key: "spam_bursts", name: "Spam Bursts", left: "Off", right: "Chaos", tooltip: "Emote spam and copypasta during hype." },
                            { key: "callbacks", name: "Callbacks", left: "Low", right: "Constant", tooltip: "References to earlier in the stream." },
                        ].map((slider) => (
                            <div key={slider.key} className="slider-group" style={{ marginBottom: "0.75rem" }}>
                                <div className="slider-header" style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                                    <span className="slider-label" style={{ flex: 1 }}>{slider.name}</span>
                                    <span title={slider.tooltip} style={{ cursor: "help", opacity: 0.6 }}>ⓘ</span>
                                </div>
                                <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                                    <span style={{ fontSize: "0.7rem", color: "var(--text-secondary)", width: "60px", textAlign: "right" }}>
                                        {slider.left}
                                    </span>
                                    <input
                                        type="range"
                                        className="slider"
                                        style={{ flex: 1 }}
                                        min={0}
                                        max={100}
                                        step={25}
                                        value={chatStyle[slider.key as keyof typeof chatStyle] * 100}
                                        onChange={(e) => {
                                            const newValue = Number(e.target.value) / 100;
                                            const newStyle = { ...chatStyle, [slider.key]: newValue };
                                            setChatStyle(newStyle);
                                            setChatStylePreset("Custom");
                                            sendChatStyleUpdate(newStyle);
                                        }}
                                    />
                                    <span style={{ fontSize: "0.7rem", color: "var(--text-secondary)", width: "60px" }}>
                                        {slider.right}
                                    </span>
                                </div>
                            </div>
                        ))}
                    </div>
                )}
            </div>

            {/* Start/Stop */}
            <button
                className={`btn btn-large btn-full ${isRunning ? "btn-secondary" : "btn-primary"}`}
                onClick={isRunning ? handleStop : handleStart}
            >
                {isRunning ? "⏹ Stop Live Chat" : "▶ Start Live Chat"}
            </button>

            {/* Usage */}
            {isRunning && (
                <div className="card" style={{ marginTop: "1rem" }}>
                    <div className="slider-header">
                        <span className="slider-label">Usage: 8.5 / 15 hours</span>
                        <span className="slider-value">57%</span>
                    </div>
                    <div className="progress-bar">
                        <div className="progress-fill" style={{ width: "57%" }} />
                    </div>
                </div>
            )}
        </div>
    );
}
