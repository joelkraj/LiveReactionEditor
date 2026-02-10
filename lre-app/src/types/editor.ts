// Editor TypeScript Types

export interface VideoMeta {
  duration: number;
  fps: number;
  width: number;
  height: number;
  audio_tracks: AudioTrack[];
}

export interface AudioTrack {
  index: number;
  name: string;
  channels: number;
}

// WebcamRegion for manual region management
export interface WebcamRegion {
  id: string;
  start_time: number;   // When this region starts (seconds)
  end_time: number;     // When this region ends (seconds)
  x: number;
  y: number;
  w: number;
  h: number;
  position: string;     // "bottom-left", "center", etc.
  auto_detected: boolean;  // true for first region, false for manual
}

export interface Segment {
  start: number;
  end: number;
  context: 'webcam' | 'desktop';
}

export interface ZoomWindow {
  start: number;
  end: number;
  scale: number;
  center_x: number;
  center_y: number;
}

export interface SilenceCut {
  start: number;
  end: number;
}

export interface AnalysisStats {
  total_duration: number;
  output_duration: number;
  silence_removed: number;
  silence_pct: number;
  segment_count: number;
  zoom_window_count: number;
  max_zoom_used: number;
}

export interface WaveformData {
  mic_rms: number[];
  desktop_rms: number[];
  context: ('webcam' | 'desktop')[];
  sample_count: number;
  duration: number;
}

export interface EditSettings {
  silence_threshold_db: number;   // -70 to -20, default -40
  min_silence_duration: number;   // 1 to 10, default 3.0
  max_zoom: number;               // 1.5 to 3.0, default 2.5
  zoom_speed: 'smooth' | 'medium' | 'snappy' | 'instant';
  use_whisper: boolean;           // use whisper for speech detection
  whisper_model_size: 'tiny' | 'base' | 'small';
}

export interface ExportProgress {
  progress: number;
  stage: string;
  eta_seconds: number;
}

export type EditorError =
  | { type: 'VIDEO_LOAD_FAILED'; message: string }
  | { type: 'NO_FACES_DETECTED'; canDrawManually: true }
  | { type: 'ANALYSIS_FAILED'; stage: string; message: string }
  | { type: 'EXPORT_FAILED'; message: string; canRetry: boolean }
  | { type: 'EXPORT_CANCELLED'; partialOutput: string | null }
  | { type: 'INSUFFICIENT_EXPORTS'; currentUsage: number; limit: number };

export type AnalysisStatus = 'idle' | 'analyzing' | 'complete' | 'error';
export type ExportStatus = 'idle' | 'exporting' | 'complete' | 'error' | 'cancelled';

export const DEFAULT_EDIT_SETTINGS: EditSettings = {
  silence_threshold_db: -40,
  min_silence_duration: 1.5,
  max_zoom: 2.5,
  zoom_speed: 'instant',
  use_whisper: false,
  whisper_model_size: 'base',
};
