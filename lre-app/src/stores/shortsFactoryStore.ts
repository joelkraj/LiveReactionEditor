import { create } from 'zustand';
import { invoke } from '@tauri-apps/api/core';
import { listen, type UnlistenFn } from '@tauri-apps/api/event';

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export interface SFSession {
  id: string;
  file_path: string;
  marker_path: string | null;
  duration: number;
  clip_count: number;
  status: string; // pending, analyzing, analyzed, exporting, done, failed
  created_at: string;
  analyzed_at: string | null;
  error_message: string | null;
}

export interface SFClip {
  id: string;
  session_id: string;
  clip_start: number;
  clip_end: number;
  duration: number;
  score: number;
  marker_type: string; // marked, auto
  voice_energy: number;
  desktop_energy: number;
  status: string; // detected, selected, exported, skipped
  export_path: string | null;
  created_at: string;
}

export interface SFBatchJob {
  id: string;
  input_file: string;
  marker_path: string | null;
  session_id: string | null;
  status: string; // pending, processing, exporting, completed, failed
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  progress_percent: number;
  progress_stage: string;
  error_message: string | null;
  clips_exported: number;
  total_clips: number;
}

export interface SFEnhancedSettings {
  enableCaptions: boolean;
  enableFaceZoom: boolean;
  autoDetectPlayer: boolean;
  captionFontSize: number;
  captionFontName: string;
  whisperModelSize: string;
}

type FactoryStatus = 'idle' | 'analyzing' | 'exporting' | 'error';

interface SFProgress {
  percent: number;
  stage: string;
}

// ---------------------------------------------------------------------------
// Store
// ---------------------------------------------------------------------------

interface ShortsFactoryState {
  // Data
  sessions: SFSession[];
  selectedSessionId: string | null;
  clips: SFClip[];
  selectedClipIds: Set<string>;

  // Batch automation
  batchRunning: boolean;
  batchJobs: SFBatchJob[];

  // Enhanced editing settings
  enhancedSettings: SFEnhancedSettings;

  // Status
  status: FactoryStatus;
  progress: SFProgress;
  error: string | null;

  // Actions — batch automation
  startBatchAutomation: (workspacePath: string) => Promise<void>;
  stopBatchAutomation: () => Promise<void>;
  checkBatchStatus: () => Promise<void>;
  loadBatchJobs: (workspacePath: string) => Promise<void>;
  deleteBatchJob: (workspacePath: string, jobId: string) => Promise<void>;

  // Actions — sessions
  loadSessions: (workspacePath: string) => Promise<void>;
  analyzeSession: (
    workspacePath: string,
    videoPath: string,
    micTrack?: number,
    desktopTrack?: number,
  ) => Promise<void>;
  deleteSession: (workspacePath: string, sessionId: string) => Promise<void>;
  selectSession: (sessionId: string | null) => void;

  // Actions — clips
  loadClips: (workspacePath: string, sessionId: string) => Promise<void>;
  toggleClipSelection: (clipId: string) => void;
  selectAllClips: () => void;
  deselectAllClips: () => void;
  exportSelectedClips: (
    workspacePath: string,
    sessionId: string,
    micTrack?: number,
    desktopTrack?: number,
    micVolume?: number,
    desktopVolume?: number,
  ) => Promise<void>;

  // Actions — enhanced settings
  updateEnhancedSettings: (settings: Partial<SFEnhancedSettings>) => void;

  // Reset
  reset: () => void;
}

const defaultEnhancedSettings: SFEnhancedSettings = {
  enableCaptions: true,
  enableFaceZoom: true,
  autoDetectPlayer: false,
  captionFontSize: 80,
  captionFontName: 'Komika Axis',
  whisperModelSize: 'base',
};

const initialState = {
  sessions: [] as SFSession[],
  selectedSessionId: null as string | null,
  clips: [] as SFClip[],
  selectedClipIds: new Set<string>(),
  batchRunning: false,
  batchJobs: [] as SFBatchJob[],
  enhancedSettings: { ...defaultEnhancedSettings },
  status: 'idle' as FactoryStatus,
  progress: { percent: 0, stage: '' },
  error: null as string | null,
};

export const useShortsFactoryStore = create<ShortsFactoryState>((set, get) => ({
  ...initialState,

  // -----------------------------------------------------------------------
  // Batch Automation
  // -----------------------------------------------------------------------

  startBatchAutomation: async (workspacePath) => {
    try {
      await invoke('sf_batch_start', { workspacePath });
      set({ batchRunning: true });
    } catch (e) {
      console.error('Failed to start SF batch automation:', e);
    }
  },

  stopBatchAutomation: async () => {
    try {
      await invoke('sf_batch_stop');
      set({ batchRunning: false });
    } catch (e) {
      console.error('Failed to stop SF batch automation:', e);
    }
  },

  checkBatchStatus: async () => {
    try {
      const running = await invoke<boolean>('sf_batch_is_running');
      set({ batchRunning: running });
    } catch (e) {
      console.error('Failed to check SF batch status:', e);
    }
  },

  loadBatchJobs: async (workspacePath) => {
    try {
      const result = await invoke<{ success: boolean; jobs: SFBatchJob[] }>(
        'sf_batch_get_jobs',
        { workspacePath },
      );
      if (result.success) {
        set({ batchJobs: result.jobs || [] });
      }
    } catch (e) {
      console.error('Failed to load SF batch jobs:', e);
    }
  },

  deleteBatchJob: async (workspacePath, jobId) => {
    try {
      await invoke('sf_batch_delete_job', { workspacePath, jobId });
      set((state) => ({
        batchJobs: state.batchJobs.filter((j) => j.id !== jobId),
      }));
    } catch (e) {
      console.error('Failed to delete SF batch job:', e);
    }
  },

  // -----------------------------------------------------------------------
  // Sessions
  // -----------------------------------------------------------------------

  loadSessions: async (workspacePath) => {
    try {
      const result = await invoke<{ type: string; sessions: SFSession[] }>(
        'sf_list_sessions',
        { workspacePath },
      );
      set({ sessions: result.sessions || [] });
    } catch (e) {
      console.error('Failed to load SF sessions:', e);
    }
  },

  analyzeSession: async (workspacePath, videoPath, micTrack = 0, desktopTrack = 1) => {
    set({
      status: 'analyzing',
      progress: { percent: 0, stage: 'Starting analysis...' },
      error: null,
    });

    // Listen for streaming progress events
    let unlisten: UnlistenFn | null = null;
    try {
      unlisten = await listen<Record<string, unknown>>('sf_event', (event) => {
        const data = event.payload;
        if (data.type === 'sf_progress') {
          set({
            progress: {
              percent: (data.percent as number) || 0,
              stage: (data.stage as string) || '',
            },
          });
        }
      });
    } catch (e) {
      console.warn('Failed to setup SF event listener:', e);
    }

    try {
      const result = await invoke<Record<string, unknown>>('sf_analyze_session', {
        workspacePath,
        videoPath,
        micTrack,
        desktopTrack,
      });

      // Check for error event
      if (result.type === 'sf_error') {
        throw new Error((result.error as string) || 'Analysis failed');
      }

      set({
        status: 'idle',
        progress: { percent: 100, stage: 'Analysis complete' },
      });

      // Reload sessions list
      await get().loadSessions(workspacePath);

      // Auto-select the new session and load its clips
      if (result.type === 'sf_analysis_done') {
        const sessionId = result.session_id as string;
        set({ selectedSessionId: sessionId });
        await get().loadClips(workspacePath, sessionId);
      }
    } catch (e) {
      console.error('SF analysis failed:', e);
      set({
        status: 'error',
        error: String(e),
        progress: { percent: 0, stage: '' },
      });
    } finally {
      if (unlisten) unlisten();
    }
  },

  deleteSession: async (workspacePath, sessionId) => {
    try {
      await invoke('sf_delete_session', { workspacePath, sessionId });
      set((state) => ({
        sessions: state.sessions.filter((s) => s.id !== sessionId),
        selectedSessionId:
          state.selectedSessionId === sessionId ? null : state.selectedSessionId,
        clips: state.selectedSessionId === sessionId ? [] : state.clips,
        selectedClipIds:
          state.selectedSessionId === sessionId ? new Set() : state.selectedClipIds,
      }));
    } catch (e) {
      console.error('Failed to delete SF session:', e);
    }
  },

  selectSession: (sessionId) => {
    set({
      selectedSessionId: sessionId,
      clips: [],
      selectedClipIds: new Set(),
    });
  },

  // -----------------------------------------------------------------------
  // Clips
  // -----------------------------------------------------------------------

  loadClips: async (workspacePath, sessionId) => {
    try {
      const result = await invoke<{ type: string; clips: SFClip[] }>(
        'sf_get_clips',
        { workspacePath, sessionId },
      );
      set({ clips: result.clips || [] });
    } catch (e) {
      console.error('Failed to load SF clips:', e);
    }
  },

  toggleClipSelection: (clipId) => {
    set((state) => {
      const next = new Set(state.selectedClipIds);
      if (next.has(clipId)) {
        next.delete(clipId);
      } else {
        next.add(clipId);
      }
      return { selectedClipIds: next };
    });
  },

  selectAllClips: () => {
    set((state) => ({
      selectedClipIds: new Set(state.clips.map((c) => c.id)),
    }));
  },

  deselectAllClips: () => {
    set({ selectedClipIds: new Set() });
  },

  exportSelectedClips: async (
    workspacePath,
    sessionId,
    micTrack = 0,
    desktopTrack = 1,
    micVolume = 1.0,
    desktopVolume = 0.8,
  ) => {
    const { selectedClipIds } = get();
    if (selectedClipIds.size === 0) return;

    set({
      status: 'exporting',
      progress: { percent: 0, stage: 'Starting export...' },
      error: null,
    });

    // Listen for progress
    let unlisten: UnlistenFn | null = null;
    try {
      unlisten = await listen<Record<string, unknown>>('sf_event', (event) => {
        const data = event.payload;
        if (data.type === 'sf_progress' || (data.progress !== undefined)) {
          set({
            progress: {
              percent: (data.percent as number) ?? (data.progress as number) ?? 0,
              stage: (data.stage as string) || '',
            },
          });
        }
      });
    } catch (e) {
      console.warn('Failed to setup SF export listener:', e);
    }

    try {
      const clipIdsStr = Array.from(selectedClipIds).join(',');

      const es = get().enhancedSettings;
      await invoke('sf_export_clips', {
        workspacePath,
        sessionId,
        clipIds: clipIdsStr,
        micTrack,
        desktopTrack,
        micVolume,
        desktopVolume,
        enableCaptions: es.enableCaptions,
        enableFaceZoom: es.enableFaceZoom,
        autoDetectPlayer: es.autoDetectPlayer,
        captionFontSize: es.captionFontSize,
        captionFontName: es.captionFontName,
        whisperModelSize: es.whisperModelSize,
      });

      set({
        status: 'idle',
        progress: { percent: 100, stage: 'Export complete' },
      });

      // Reload clips to get updated export statuses
      await get().loadClips(workspacePath, sessionId);
    } catch (e) {
      console.error('SF export failed:', e);
      set({
        status: 'error',
        error: String(e),
        progress: { percent: 0, stage: '' },
      });
    } finally {
      if (unlisten) unlisten();
    }
  },

  updateEnhancedSettings: (settings) => {
    set((state) => ({
      enhancedSettings: { ...state.enhancedSettings, ...settings },
    }));
  },

  reset: () => set(initialState),
}));
