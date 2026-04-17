import { create } from 'zustand';
import { invoke } from '@tauri-apps/api/core';
import { listen, UnlistenFn } from '@tauri-apps/api/event';
import {
  VideoMeta,
  Segment,
  ZoomWindow,
  SilenceCut,
  EditSettings,
  AnalysisStats,
  AnalysisStatus,
  ExportStatus,
  EditorError,
  WebcamRegion,
  DEFAULT_EDIT_SETTINGS,
} from '../types/editor';

interface EditorState {
  // Video state
  videoPath: string | null;
  videoMeta: VideoMeta | null;
  firstFrame: string | null;

  // Audio track selection
  micTrack: number | null;
  desktopTrack: number | null;

  // Webcam regions
  webcamRegions: WebcamRegion[];
  activeRegionId: string | null;
  isDrawingRegion: boolean;
  regionsConfirmed: boolean;

  // Edit settings
  settings: EditSettings;

  // Analysis state
  analysisStatus: AnalysisStatus;
  analysisProgress: { stage: string; percent: number };
  segments: Segment[];
  zoomWindows: ZoomWindow[];
  silenceCuts: SilenceCut[];
  stats: AnalysisStats | null;

  // Export state
  exportStatus: ExportStatus;
  exportProgress: { percent: number; stage: string; eta: number };
  outputPath: string | null;

  // Preview state
  previewTimestamp: number;
  previewFrame: string | null;
  showZoomOverlay: boolean;

  // Error state
  error: EditorError | null;

  // UI state
  isLoading: boolean;
  loadingMessage: string;

  // Actions
  loadVideo: (path: string) => Promise<void>;
  addRegion: (region: { x: number; y: number; w: number; h: number }) => Promise<void>;
  deleteRegion: (regionId: string) => Promise<void>;
  setDrawingMode: (enabled: boolean) => void;
  confirmRegions: () => void;
  getRegionAtTime: (timestamp: number) => WebcamRegion | null;
  setMicTrack: (track: number) => void;
  setDesktopTrack: (track: number) => void;
  updateSettings: (settings: Partial<EditSettings>) => void;
  analyze: () => Promise<void>;
  seekPreview: (timestamp: number) => Promise<void>;
  startExport: (outputPath: string) => Promise<void>;
  cancelExport: () => Promise<void>;
  clearError: () => void;
  reset: () => void;
}

const initialState = {
  videoPath: null,
  videoMeta: null,
  firstFrame: null,
  micTrack: null,
  desktopTrack: null,
  webcamRegions: [],
  activeRegionId: null,
  isDrawingRegion: false,
  regionsConfirmed: false,
  settings: DEFAULT_EDIT_SETTINGS,
  analysisStatus: 'idle' as AnalysisStatus,
  analysisProgress: { stage: '', percent: 0 },
  segments: [],
  zoomWindows: [],
  silenceCuts: [],
  stats: null,
  exportStatus: 'idle' as ExportStatus,
  exportProgress: { percent: 0, stage: '', eta: 0 },
  outputPath: null,
  previewTimestamp: 0,
  previewFrame: null,
  showZoomOverlay: true,
  error: null,
  isLoading: false,
  loadingMessage: '',
};

export const useEditorStore = create<EditorState>((set, get) => ({
  ...initialState,

  loadVideo: async (path: string) => {
    set({ isLoading: true, loadingMessage: 'Loading video...', error: null });

    try {
      // Load video metadata
      const metaResult = await invoke<{
        success: boolean;
        duration: number;
        fps: number;
        width: number;
        height: number;
        audio_tracks: Array<{ index: number; title: string; channels: number }>;
      }>('editor_load_video', { videoPath: path });

      const meta: VideoMeta = {
        duration: metaResult.duration,
        fps: metaResult.fps,
        width: metaResult.width,
        height: metaResult.height,
        audio_tracks: metaResult.audio_tracks.map(t => ({
          index: t.index,
          name: t.title,
          channels: t.channels,
        })),
      };

      // Auto-select audio tracks
      let micTrack: number | null = null;
      let desktopTrack: number | null = null;

      if (meta.audio_tracks.length >= 2) {
        micTrack = 0;
        desktopTrack = 1;
      } else if (meta.audio_tracks.length === 1) {
        micTrack = 0;
        desktopTrack = 0;
      }

      set({
        videoPath: path,
        videoMeta: meta,
        micTrack,
        desktopTrack,
        loadingMessage: 'Loading preview...',
      });

      // Fetch a still frame at t=0 for the preview image
      try {
        const previewResult = await invoke<{ success: boolean; image_base64: string }>(
          'editor_preview_frame', { videoPath: path, timestamp: 0.0 }
        );
        if (previewResult.success && previewResult.image_base64) {
          set({ previewFrame: previewResult.image_base64, firstFrame: previewResult.image_base64 });
        }
      } catch (previewErr) {
        console.warn('Could not load preview frame:', previewErr);
      }

      set({
        isLoading: false,
        loadingMessage: '',
        // Prompt user to draw facecam region
        error: { type: 'NO_FACES_DETECTED', canDrawManually: true },
      });
    } catch (e) {
      set({
        isLoading: false,
        loadingMessage: '',
        error: { type: 'VIDEO_LOAD_FAILED', message: String(e) },
      });
    }
  },

  addRegion: async (region: { x: number; y: number; w: number; h: number }) => {
    const { videoPath, webcamRegions, previewTimestamp } = get();
    if (!videoPath) return;

    try {
      const result = await invoke<{
        success: boolean;
        regions: WebcamRegion[];
      }>('editor_add_webcam_region', {
        videoPath,
        currentRegions: webcamRegions,
        newRegion: region,
        timestamp: previewTimestamp,
      });

      if (result.success) {
        set({
          webcamRegions: result.regions,
          activeRegionId: result.regions[result.regions.length - 1]?.id,
          isDrawingRegion: false,
          regionsConfirmed: false,
        });
      }
    } catch (e) {
      console.error('Failed to add region:', e);
    }
  },

  deleteRegion: async (regionId: string) => {
    const { videoPath, webcamRegions } = get();
    if (!videoPath) return;

    try {
      const result = await invoke<{
        success: boolean;
        regions: WebcamRegion[];
      }>('editor_delete_webcam_region', {
        videoPath,
        currentRegions: webcamRegions,
        regionId,
      });

      if (result.success) {
        set({
          webcamRegions: result.regions,
          regionsConfirmed: false,
        });
      }
    } catch (e) {
      console.error('Failed to delete region:', e);
    }
  },

  setDrawingMode: (enabled: boolean) => {
    set({ isDrawingRegion: enabled });
  },

  confirmRegions: () => {
    set({ regionsConfirmed: true });
  },

  getRegionAtTime: (timestamp: number) => {
    const { webcamRegions } = get();
    return webcamRegions.find(r =>
      r.start_time <= timestamp && timestamp <= r.end_time
    ) || null;
  },

  setMicTrack: (track: number) => set({ micTrack: track }),
  setDesktopTrack: (track: number) => set({ desktopTrack: track }),

  updateSettings: (newSettings: Partial<EditSettings>) => {
    set((state) => ({
      settings: { ...state.settings, ...newSettings },
    }));
  },

  analyze: async () => {
    const { videoPath, micTrack, desktopTrack, settings, webcamRegions } = get();
    if (!videoPath || micTrack === null) return;

    set({
      analysisStatus: 'analyzing',
      analysisProgress: { stage: 'Analyzing audio...', percent: 0 },
      error: null,
    });

    try {
      const regionsForBackend = webcamRegions.map(r => ({
        start_time: r.start_time,
        end_time: r.end_time,
        x: r.x, y: r.y, w: r.w, h: r.h,
      }));

      const result = await invoke<{
        success: boolean;
        segments: Array<{ start: number; end: number; context: string }>;
        zoom_windows: Array<{ start: number; end: number; scale: number; center_x: number; center_y: number }>;
        silence_cuts: Array<{ start: number; end: number }>;
        stats: AnalysisStats;
      }>('editor_analyze', {
        videoPath,
        micTrack,
        desktopTrack: desktopTrack ?? micTrack,
        webcamRegions: regionsForBackend.length > 0 ? regionsForBackend : null,
        silenceThresholdDb: settings.silence_threshold_db,
        minSilenceDuration: settings.min_silence_duration,
        maxZoom: settings.max_zoom,
        zoomSpeed: settings.zoom_speed,
      });

      const segments: Segment[] = result.segments.map(s => ({
        start: s.start,
        end: s.end,
        context: s.context as 'webcam' | 'desktop',
      }));

      const zoomWindows: ZoomWindow[] = result.zoom_windows.map(zw => ({
        start: zw.start,
        end: zw.end,
        scale: zw.scale,
        center_x: zw.center_x,
        center_y: zw.center_y,
      }));

      const silenceCuts: SilenceCut[] = result.silence_cuts.map(sc => ({
        start: sc.start,
        end: sc.end,
      }));

      console.log(`Analysis complete: ${segments.length} segments, ${zoomWindows.length} zoom windows, ${result.stats.silence_pct}% silence removed`);

      set({
        analysisStatus: 'complete',
        analysisProgress: { stage: 'Complete', percent: 100 },
        segments,
        zoomWindows,
        silenceCuts,
        stats: result.stats,
      });
    } catch (e) {
      console.error('Analysis failed:', e);
      set({
        analysisStatus: 'error',
        error: { type: 'ANALYSIS_FAILED', stage: 'audio_analysis', message: String(e) },
      });
    }
  },

  seekPreview: async (timestamp: number) => {
    const { videoPath } = get();
    if (!videoPath) return;

    set({ previewTimestamp: timestamp });

    try {
      const result = await invoke<{ success: boolean; image_base64: string }>('editor_preview_frame', {
        videoPath,
        timestamp,
      });
      set({ previewFrame: result.image_base64 });
    } catch (e) {
      console.error('Preview frame error:', e);
    }
  },

  startExport: async (outputPath: string) => {
    const { videoPath, segments, zoomWindows, webcamRegions, videoMeta, micTrack, desktopTrack } = get();
    if (!videoPath) return;

    set({
      exportStatus: 'exporting',
      exportProgress: { percent: 0, stage: 'Starting export...', eta: 0 },
      outputPath,
      error: null,
    });

    let unlisten: UnlistenFn | null = null;
    try {
      unlisten = await listen<{ progress: number; stage: string }>('export_progress', (event) => {
        const { progress, stage } = event.payload;
        set({
          exportProgress: {
            percent: progress,
            stage: stage || 'Encoding...',
            eta: 0,
          },
        });
      });
    } catch (e) {
      console.warn('Failed to setup progress listener:', e);
    }

    try {
      const regionsForExport = webcamRegions.map(r => ({
        start_time: r.start_time, end_time: r.end_time,
        x: r.x, y: r.y, w: r.w, h: r.h,
      }));

      console.log(`[LRE Export] Sending: ${segments.length} segments, ${zoomWindows.length} zoom windows`);
      console.log(`[LRE Export] Segment contexts:`, segments.map(s => s.context));
      if (zoomWindows.length > 0) {
        console.log(`[LRE Export] First zoom window:`, zoomWindows[0]);
      }

      const result = await invoke<{ success: boolean; encoder_used?: string }>('editor_export', {
        videoPath,
        outputPath,
        segments,
        zoomWindows,
        webcamRegions: regionsForExport,
        micTrack: micTrack ?? 0,
        desktopTrack: desktopTrack ?? -1,
        videoWidth: videoMeta?.width ?? 1920,
        videoHeight: videoMeta?.height ?? 1080,
      });

      console.log('Export complete! Encoder used:', result.encoder_used);

      set({
        exportStatus: 'complete',
        exportProgress: { percent: 100, stage: 'Complete', eta: 0 },
      });
    } catch (e) {
      console.error('Export failed:', e);
      const msg = String(e);
      if (msg.includes('cancelled')) {
        set({ exportStatus: 'cancelled' });
      } else {
        set({
          exportStatus: 'error',
          error: { type: 'EXPORT_FAILED', message: msg, canRetry: true },
        });
      }
    } finally {
      if (unlisten) unlisten();
    }
  },

  cancelExport: async () => {
    try {
      await invoke('editor_cancel_export');
      set({ exportStatus: 'cancelled' });
    } catch (e) {
      console.error('Cancel export error:', e);
    }
  },

  clearError: () => set({ error: null }),

  reset: () => set(initialState),
}));
