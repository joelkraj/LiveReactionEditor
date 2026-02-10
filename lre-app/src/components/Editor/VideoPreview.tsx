import { useRef, useState, useEffect } from 'react';
import { convertFileSrc } from '@tauri-apps/api/core';
import { useEditorStore } from '../../stores/editorStore';
import { useShortsStore } from '../../stores/shortsStore';
import { Timeline } from './Timeline';

function formatTime(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  return `${mins}:${secs.toString().padStart(2, '0')}`;
}

export function VideoPreview() {
  const {
    videoPath,
    previewTimestamp,
    previewFrame,
    videoMeta,
    showZoomOverlay,
    segments,
    webcamRegions,
    isDrawingRegion,
    seekPreview,
    addRegion,
    setDrawingMode,
  } = useEditorStore();

  const {
    isDrawingShortsDesktop,
    shortsDesktopRegion,
    setShortsDesktopRegion,
    setDrawingShortsDesktop,
  } = useShortsStore();

  const isAnyDrawingMode = isDrawingRegion || isDrawingShortsDesktop;

  const videoRef = useRef<HTMLVideoElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [drawStart, setDrawStart] = useState<{ x: number; y: number } | null>(null);
  const [drawCurrent, setDrawCurrent] = useState<{ x: number; y: number } | null>(null);

  const duration = videoMeta?.duration || 0;

  // Get current webcam region for overlay
  const currentRegion = webcamRegions.find(r =>
    r.start_time <= previewTimestamp && previewTimestamp <= r.end_time
  );

  // Convert local file path to video source URL
  const videoSrc = videoPath ? convertFileSrc(videoPath) : null;

  // Sync video time with store when seeking via scrubber
  useEffect(() => {
    if (videoRef.current && !isPlaying) {
      const diff = Math.abs(videoRef.current.currentTime - previewTimestamp);
      if (diff > 0.5) {
        videoRef.current.currentTime = previewTimestamp;
      }
    }
  }, [previewTimestamp, isPlaying]);

  // Update current time during playback
  const handleTimeUpdate = () => {
    if (videoRef.current) {
      setCurrentTime(videoRef.current.currentTime);
    }
  };

  // Play/pause toggle
  const togglePlay = () => {
    if (videoRef.current) {
      if (isPlaying) {
        videoRef.current.pause();
      } else {
        videoRef.current.play();
      }
      setIsPlaying(!isPlaying);
    }
  };

  // Handle scrubber change
  const handleSeek = (e: React.ChangeEvent<HTMLInputElement>) => {
    const newTime = parseFloat(e.target.value);
    if (videoRef.current) {
      videoRef.current.currentTime = newTime;
      setCurrentTime(newTime);
    }
    seekPreview(newTime);
  };

  // Skip forward/backward
  const skip = (delta: number) => {
    if (videoRef.current) {
      const newTime = Math.max(0, Math.min(duration, videoRef.current.currentTime + delta));
      videoRef.current.currentTime = newTime;
      setCurrentTime(newTime);
      seekPreview(newTime);
    }
  };

  // Convert screen coordinates to video coordinates
  const screenToVideo = (screenX: number, screenY: number) => {
    if (!containerRef.current || !videoMeta) return null;

    const rect = containerRef.current.getBoundingClientRect();
    const scaleX = videoMeta.width / rect.width;
    const scaleY = videoMeta.height / rect.height;

    return {
      x: Math.round((screenX - rect.left) * scaleX),
      y: Math.round((screenY - rect.top) * scaleY),
    };
  };

  // Mouse handlers for drawing
  const handleMouseDown = (e: React.MouseEvent) => {
    if (!isAnyDrawingMode) return;

    const pos = screenToVideo(e.clientX, e.clientY);
    if (pos) {
      setDrawStart(pos);
      setDrawCurrent(pos);
    }
  };

  const handleMouseMove = (e: React.MouseEvent) => {
    if (!isAnyDrawingMode || !drawStart) return;

    const pos = screenToVideo(e.clientX, e.clientY);
    if (pos) {
      setDrawCurrent(pos);
    }
  };

  const handleMouseUp = async () => {
    if (!isAnyDrawingMode || !drawStart || !drawCurrent || !videoMeta) return;

    // Calculate region from draw points
    const x = Math.min(drawStart.x, drawCurrent.x);
    const y = Math.min(drawStart.y, drawCurrent.y);
    const w = Math.abs(drawCurrent.x - drawStart.x);
    const h = Math.abs(drawCurrent.y - drawStart.y);

    // Minimum size check (at least 20x20 pixels)
    if (w > 20 && h > 20) {
      // Clamp to video bounds
      const region = {
        x: Math.max(0, Math.min(x, videoMeta.width - w)),
        y: Math.max(0, Math.min(y, videoMeta.height - h)),
        w: Math.min(w, videoMeta.width - x),
        h: Math.min(h, videoMeta.height - y),
      };

      if (isDrawingShortsDesktop) {
        setShortsDesktopRegion(region);
      } else {
        await addRegion(region);
      }
    } else {
      // Too small, cancel drawing
      if (isDrawingShortsDesktop) {
        setDrawingShortsDesktop(false);
      } else {
        setDrawingMode(false);
      }
    }

    setDrawStart(null);
    setDrawCurrent(null);
  };

  // Calculate drawing rectangle for overlay
  const getDrawingRect = () => {
    if (!drawStart || !drawCurrent || !videoMeta || !containerRef.current || !isAnyDrawingMode) return null;

    const rect = containerRef.current.getBoundingClientRect();
    const scaleX = rect.width / videoMeta.width;
    const scaleY = rect.height / videoMeta.height;

    const x = Math.min(drawStart.x, drawCurrent.x) * scaleX;
    const y = Math.min(drawStart.y, drawCurrent.y) * scaleY;
    const w = Math.abs(drawCurrent.x - drawStart.x) * scaleX;
    const h = Math.abs(drawCurrent.y - drawStart.y) * scaleY;

    return { left: x, top: y, width: w, height: h };
  };

  const drawingRect = getDrawingRect();

  // Find current segment for zoom indicator
  const displayTime = isPlaying ? currentTime : previewTimestamp;
  const currentSegment = segments?.find(
    (s) => displayTime >= s.start && displayTime < s.end
  );


  return (
    <div className="card video-preview-card">
      <div className="video-preview-header">
        <h2 className="card-title">Video Preview</h2>
        {currentSegment && (
          <span className="zoom-indicator">
            {currentSegment.context === 'webcam' ? '📹 Webcam' : '🖥️ Desktop'}
          </span>
        )}
      </div>

      <div
        ref={containerRef}
        className={`video-preview-container ${isAnyDrawingMode ? 'drawing-mode' : ''}`}
        onMouseDown={handleMouseDown}
        onMouseMove={handleMouseMove}
        onMouseUp={handleMouseUp}
        onMouseLeave={() => {
          setDrawStart(null);
          setDrawCurrent(null);
        }}
      >
        {videoSrc && (
          <video
            key={videoSrc}
            ref={videoRef}
            src={videoSrc}
            className={`video-preview-video ${isPlaying ? 'visible' : 'hidden-behind-poster'}`}
            onTimeUpdate={handleTimeUpdate}
            onEnded={() => setIsPlaying(false)}
            onPause={() => setIsPlaying(false)}
            onPlay={() => setIsPlaying(true)}
            onError={(e) => console.error("Video Error:", e.currentTarget.error, "Src:", videoSrc)}
            muted
            playsInline
          />
        )}

        {previewFrame ? (
          <img
            src={`data:image/jpeg;base64,${previewFrame}`}
            alt="Preview"
            className="video-preview-image"
            draggable={false}
          />
        ) : (
          <div className="video-preview-placeholder">
            <span>Load a video to preview</span>
          </div>
        )}

        {/* New: Current webcam region overlay */}
        {showZoomOverlay && currentRegion && videoMeta && (
          <div
            className="webcam-overlay region-overlay"
            style={{
              left: `${(currentRegion.x / videoMeta.width) * 100}%`,
              top: `${(currentRegion.y / videoMeta.height) * 100}%`,
              width: `${(currentRegion.w / videoMeta.width) * 100}%`,
              height: `${(currentRegion.h / videoMeta.height) * 100}%`,
            }}
          >
            <span className="webcam-label">{currentRegion.position}</span>
          </div>
        )}

        {/* Shorts desktop region overlay */}
        {shortsDesktopRegion && videoMeta && !isDrawingShortsDesktop && (
          <div
            style={{
              position: 'absolute',
              left: `${(shortsDesktopRegion.x / videoMeta.width) * 100}%`,
              top: `${(shortsDesktopRegion.y / videoMeta.height) * 100}%`,
              width: `${(shortsDesktopRegion.w / videoMeta.width) * 100}%`,
              height: `${(shortsDesktopRegion.h / videoMeta.height) * 100}%`,
              border: '2px solid #f59e0b',
              background: 'rgba(245, 158, 11, 0.1)',
              borderRadius: '4px',
              pointerEvents: 'none',
              zIndex: 5,
            }}
          >
            <span style={{
              position: 'absolute',
              top: '-18px',
              left: '4px',
              background: '#f59e0b',
              color: '#000',
              fontSize: '0.6rem',
              fontWeight: 700,
              padding: '1px 6px',
              borderRadius: '3px',
            }}>
              Desktop Crop
            </span>
          </div>
        )}

        {/* Drawing rectangle (while drawing) */}
        {isAnyDrawingMode && drawingRect && (
          <div
            className="drawing-rect"
            style={{
              left: drawingRect.left,
              top: drawingRect.top,
              width: drawingRect.width,
              height: drawingRect.height,
              borderColor: isDrawingShortsDesktop ? '#f59e0b' : undefined,
            }}
          />
        )}

        {/* Drawing mode indicator */}
        {isAnyDrawingMode && (
          <div className="drawing-mode-indicator">
            {isDrawingShortsDesktop
              ? 'Draw desktop content region for shorts'
              : 'Click and drag to draw region'
            }
          </div>
        )}
      </div>

      {/* Playback controls */}
      <div className="video-controls">
        <button className="btn btn-icon" onClick={() => skip(-5)} title="Back 5s">
          ⏪
        </button>
        <button className="btn btn-icon btn-play" onClick={togglePlay} title={isPlaying ? 'Pause' : 'Play'}>
          {isPlaying ? '⏸' : '▶️'}
        </button>
        <button className="btn btn-icon" onClick={() => skip(5)} title="Forward 5s">
          ⏩
        </button>

        <input
          type="range"
          className="video-scrubber"
          min={0}
          max={duration}
          step={0.1}
          value={displayTime}
          onChange={handleSeek}
        />

        <span className="video-time">
          {formatTime(displayTime)} / {formatTime(duration)}
        </span>
      </div>

      {/* Timeline with cuts visualization */}
      <Timeline />
    </div>
  );
}
