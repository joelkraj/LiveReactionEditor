import { open } from "@tauri-apps/plugin-dialog";
import { useEditorStore } from "../stores/editorStore";
import { AutomationPanel } from "../components/Editor/AutomationPanel";
import { VideoPreview } from "../components/Editor/VideoPreview";
import { TrackSelector } from "../components/Editor/TrackSelector";
import { RegionManager } from "../components/Editor/RegionManager";
import { EditSettings } from "../components/Editor/EditSettings";
import { ActionButtons } from "../components/Editor/ActionButtons";
import { AnalysisStats } from "../components/Editor/AnalysisStats";
import { ExportProgressModal } from "../components/Editor/ExportProgressModal";
import { ProgressBar } from "../components/shared/ProgressBar";

function formatTime(seconds: number): string {
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    return `${mins}:${secs.toString().padStart(2, '0')}`;
}

export default function EditorView() {
    const {
        videoPath,
        videoMeta,
        isLoading,
        loadingMessage,
        error,
        analysisStatus,
        analysisProgress,
        loadVideo,
        clearError,
        reset,
        setDrawingMode
    } = useEditorStore();

    const handleSelectVideo = async () => {
        try {
            const selected = await open({
                multiple: false,
                filters: [{ name: "Video", extensions: ["mp4", "mkv", "mov", "avi", "webm"] }]
            });

            if (selected) {
                await loadVideo(selected as string);
            }
        } catch (err) {
            console.error("File selection error:", err);
        }
    };

    const handleDrop = (e: React.DragEvent) => {
        e.preventDefault();
        // Tauri drag-drop provides paths differently - for now just prevent default
        // Full drag-drop support requires @tauri-apps/plugin-drag-drop
    };

    const handleDragOver = (e: React.DragEvent) => {
        e.preventDefault();
    };

    const startManualDrawing = () => {
        setDrawingMode(true);
        clearError();
    };

    // Show import screen if no video loaded
    if (!videoPath) {
        return (
            <div className="editor-view">
                <div
                    className="card import-card"
                    onDrop={handleDrop}
                    onDragOver={handleDragOver}
                >
                    <h2 className="card-title">Import Video</h2>
                    <p className="import-subtitle">
                        Select a reaction video to begin editing
                    </p>
                    <button
                        className="btn btn-primary btn-large"
                        onClick={handleSelectVideo}
                        disabled={isLoading}
                    >
                        📁 Select Video File
                    </button>
                    <p className="import-hint">or drag and drop a video file here</p>

                    {isLoading && (
                        <div className="loading-overlay">
                            <div className="loading-spinner" />
                            <p>{loadingMessage}</p>
                        </div>
                    )}
                </div>

                {/* Batch Automation Panel */}
                <AutomationPanel />

                {/* Error display */}
                {error && (
                    <div className="card error-card">
                        <p className="error-message">
                            {error.type === 'VIDEO_LOAD_FAILED' && `Failed to load video: ${error.message}`}
                            {error.type === 'NO_FACES_DETECTED' && 'Draw Facecam Region'}
                        </p>
                        <div className="error-actions">
                            {error.type === 'NO_FACES_DETECTED' && (
                                <button className="btn btn-secondary" onClick={startManualDrawing}>Draw Region Manually</button>
                            )}
                            <button className="btn btn-ghost" onClick={clearError}>Dismiss</button>
                        </div>
                    </div>
                )}
            </div>
        );
    }

    // Main editor interface
    return (
        <div className="editor-view">
            {/* Loading overlay */}
            {isLoading && (
                <div className="loading-banner">
                    <div className="loading-spinner" />
                    <span>{loadingMessage}</span>
                </div>
            )}

            {/* Video info header */}
            <div className="card video-info-card">
                <div className="video-info">
                    <span className="video-path" title={videoPath}>
                        📹 {videoPath.split(/[/\\]/).pop()}
                    </span>
                    {videoMeta && (
                        <span className="video-meta">
                            {videoMeta.width}×{videoMeta.height} · {formatTime(videoMeta.duration)} · {videoMeta.fps.toFixed(1)}fps
                        </span>
                    )}
                    <button className="btn btn-ghost btn-small" onClick={reset}>
                        ✕ Close
                    </button>
                </div>
            </div>

            {/* Error display */}
            {error && (
                <div className="card error-card">
                    <p className="error-message">
                        {error.type === 'NO_FACES_DETECTED' && 'Please draw the facecam region to continue.'}
                        {error.type === 'VIDEO_LOAD_FAILED' && `Failed to load video: ${error.message}`}
                        {error.type === 'ANALYSIS_FAILED' && `Analysis failed at ${error.stage}: ${error.message}`}
                        {error.type === 'EXPORT_FAILED' && `Export failed: ${error.message}`}
                    </p>
                    <div className="error-actions">
                        {error.type === 'NO_FACES_DETECTED' && (
                            <button className="btn btn-secondary" onClick={startManualDrawing}>Draw Region Manually</button>
                        )}
                        {(error.type === 'ANALYSIS_FAILED' || (error.type === 'EXPORT_FAILED' && error.canRetry)) && (
                            <button className="btn btn-secondary" onClick={clearError}>Retry</button>
                        )}
                        <button className="btn btn-ghost" onClick={clearError}>Dismiss</button>
                    </div>
                </div>
            )}

            {/* Video Preview */}
            <VideoPreview />

            {/* Webcam Region Manager */}
            <RegionManager />

            {/* Audio Track Selection */}
            <TrackSelector />

            {/* Edit Settings */}
            <EditSettings />

            {/* Analysis Progress */}
            {analysisStatus === 'analyzing' && (
                <div className="card">
                    <ProgressBar
                        percent={analysisProgress.percent}
                        label={analysisProgress.stage}
                        color="blue"
                    />
                </div>
            )}

            {/* Analysis Stats */}
            <AnalysisStats />

            {/* Action Buttons */}
            <ActionButtons />

            {/* Batch Automation Panel */}
            <AutomationPanel />

            {/* Modals */}
            <ExportProgressModal />
        </div>
    );
}
