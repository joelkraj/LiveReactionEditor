import { create } from 'zustand';
import { invoke } from '@tauri-apps/api/core';
import { listen, type UnlistenFn } from '@tauri-apps/api/event';

export interface ClipSegment {
  start: number;
  end: number;
  label: string; // "hook", "setup", "reaction", "payoff", "full"
  focus_description?: string;
  desktop_crop?: { x: number; y: number; w: number; h: number };
}

export interface ShortCandidate {
  rank: number;
  segments?: ClipSegment[];       // Non-contiguous segments (LLM)
  clip_start: number;
  clip_end: number;
  duration: number;
  score: number;
  category: string;
  setup_text: string;
  reaction_text: string;
  thumbnail_time: number;
  // LLM fields
  hook_score?: number;
  story_score?: number;
  personality_score?: number;
  replay_score?: number;
  curiosity_score?: number;
  structure?: string;             // cold_open, buildup, hot_take, prediction, compilation, cliffhanger
  goal?: string;                  // viral, subscribe, funnel
  title?: string;
  hook_text?: string;
  caption_overlay?: string;
  why?: string;
}

export interface ShortsStats {
  total_duration: number;
  events_detected: number;
  candidates_generated: number;
  mic_words: number;
  desktop_words: number;
  webcam_pct: number;
  llm_scored?: boolean;
}

type ShortsStatus = 'idle' | 'analyzing' | 'complete' | 'error';
type ExportStatus = 'idle' | 'exporting' | 'done' | 'error';

interface ExportState {
  status: ExportStatus;
  progress: number;
  stage: string;
  error: string | null;
  outputPath: string | null;
}

interface ShortsState {
  status: ShortsStatus;
  candidates: ShortCandidate[];
  micTranscript: string;
  desktopTranscript: string;
  stats: ShortsStats | null;
  error: string | null;
  selectedIndex: number | null;
  exportStates: Record<number, ExportState>; // keyed by candidate index
  // Manual desktop region selection for shorts export
  shortsDesktopRegion: { x: number; y: number; w: number; h: number } | null;
  isDrawingShortsDesktop: boolean;

  // Actions
  analyzeShorts: (
    videoPath: string,
    micTrack: number,
    desktopTrack: number,
    modelSize?: string,
  ) => Promise<void>;
  exportShort: (
    candidateIndex: number,
    videoPath: string,
    outputPath: string,
    webcamRegion: { x: number; y: number; w: number; h: number } | null,
    micTrack: number,
    desktopTrack: number,
    videoWidth: number,
    videoHeight: number,
  ) => Promise<void>;
  setExportProgress: (candidateIndex: number, progress: number, stage: string) => void;
  selectCandidate: (index: number | null) => void;
  setShortsDesktopRegion: (region: { x: number; y: number; w: number; h: number } | null) => void;
  setDrawingShortsDesktop: (drawing: boolean) => void;
  reset: () => void;
}

const initialState = {
  status: 'idle' as ShortsStatus,
  candidates: [],
  micTranscript: '',
  desktopTranscript: '',
  stats: null,
  error: null,
  selectedIndex: null,
  exportStates: {} as Record<number, ExportState>,
  shortsDesktopRegion: null as { x: number; y: number; w: number; h: number } | null,
  isDrawingShortsDesktop: false,
};

export const useShortsStore = create<ShortsState>((set) => ({
  ...initialState,

  analyzeShorts: async (videoPath, micTrack, desktopTrack, modelSize = 'base') => {
    set({
      status: 'analyzing',
      candidates: [],
      stats: null,
      error: null,
      selectedIndex: null,
    });

    try {
      const result = await invoke<{
        success: boolean;
        candidates: ShortCandidate[];
        mic_transcript: string;
        desktop_transcript: string;
        stats: ShortsStats;
        error?: string;
      }>('shorts_analyze', {
        videoPath,
        micTrack,
        desktopTrack,
        modelSize,
      });

      if (!result.success) {
        throw new Error(result.error || 'Shorts analysis failed');
      }

      console.log(`Shorts analysis complete: ${result.candidates.length} candidates found`);

      set({
        status: 'complete',
        candidates: result.candidates,
        micTranscript: result.mic_transcript,
        desktopTranscript: result.desktop_transcript,
        stats: result.stats,
      });
    } catch (e) {
      console.error('Shorts analysis failed:', e);
      set({
        status: 'error',
        error: String(e),
      });
    }
  },

  exportShort: async (candidateIndex, videoPath, outputPath, webcamRegion, micTrack, desktopTrack, videoWidth, videoHeight) => {
    const { candidates } = useShortsStore.getState();
    const candidate = candidates[candidateIndex];
    if (!candidate) return;

    // Build segments array for export (include per-segment desktop_crop if available)
    const segments = candidate.segments && candidate.segments.length > 0
      ? candidate.segments.map(s => ({ start: s.start, end: s.end, label: s.label, ...(s.desktop_crop ? { desktop_crop: s.desktop_crop } : {}) }))
      : [{ start: candidate.clip_start, end: candidate.clip_end, label: 'full' }];

    set((state) => ({
      exportStates: {
        ...state.exportStates,
        [candidateIndex]: { status: 'exporting', progress: 0, stage: 'Starting...', error: null, outputPath: null },
      },
    }));

    // Listen for progress events
    let unlisten: UnlistenFn | null = null;
    try {
      unlisten = await listen<{ progress: number; stage: string }>('shorts_export_progress', (event) => {
        const { progress, stage } = event.payload;
        set((state) => ({
          exportStates: {
            ...state.exportStates,
            [candidateIndex]: {
              ...(state.exportStates[candidateIndex] || { status: 'exporting', error: null, outputPath: null }),
              progress,
              stage: stage || 'Encoding...',
            },
          },
        }));
      });
    } catch (e) {
      console.warn('Failed to setup shorts progress listener:', e);
    }

    try {
      // Use manually selected desktop region for export crop
      const { shortsDesktopRegion } = useShortsStore.getState();
      const desktopCropToUse = shortsDesktopRegion || null;

      const result = await invoke<{
        success: boolean;
        output: string;
        duration: number;
        error?: string;
      }>('shorts_export', {
        videoPath,
        outputPath,
        segments,
        webcamRegion,
        desktopCrop: desktopCropToUse,
        micTrack,
        desktopTrack,
        videoWidth,
        videoHeight,
        title: candidate.title || `Short #${candidate.rank}`,
      });

      if (!result.success) {
        throw new Error(result.error || 'Export failed');
      }

      console.log(`Short exported: ${result.output} (${result.duration}s)`);

      set((state) => ({
        exportStates: {
          ...state.exportStates,
          [candidateIndex]: { status: 'done', progress: 100, stage: 'Complete', error: null, outputPath: result.output },
        },
      }));
    } catch (e) {
      console.error('Short export failed:', e);
      set((state) => ({
        exportStates: {
          ...state.exportStates,
          [candidateIndex]: { status: 'error', progress: 0, stage: '', error: String(e), outputPath: null },
        },
      }));
    } finally {
      if (unlisten) unlisten();
    }
  },

  setExportProgress: (candidateIndex, progress, stage) => {
    set((state) => ({
      exportStates: {
        ...state.exportStates,
        [candidateIndex]: {
          ...(state.exportStates[candidateIndex] || { status: 'exporting', error: null, outputPath: null }),
          progress,
          stage,
        },
      },
    }));
  },

  selectCandidate: (index) => set({ selectedIndex: index }),

  setShortsDesktopRegion: (region) => set({ shortsDesktopRegion: region, isDrawingShortsDesktop: false }),

  setDrawingShortsDesktop: (drawing) => set({ isDrawingShortsDesktop: drawing }),

  reset: () => set(initialState),
}));
