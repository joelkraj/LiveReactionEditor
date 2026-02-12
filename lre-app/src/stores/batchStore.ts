import { create } from 'zustand';
import { invoke } from '@tauri-apps/api/core';
import { listen, UnlistenFn } from '@tauri-apps/api/event';
import { getSetting } from '../lib/store';

export interface BatchJob {
  id: string;
  input_file: string;
  output_file: string | null;
  status: 'pending' | 'processing' | 'completed' | 'failed';
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  progress_percent: number;
  progress_stage: string;
  error_message: string | null;
  config_json: string | null;
}

interface BatchState {
  isWatching: boolean;
  isPaused: boolean;
  jobs: BatchJob[];
  workspacePath: string;

  // Actions
  startWatching: () => Promise<void>;
  stopWatching: () => Promise<void>;
  refreshJobs: () => Promise<void>;
  deleteJob: (jobId: string) => Promise<void>;
  setWorkspacePath: (path: string) => void;
  initListener: () => Promise<UnlistenFn>;
}

export const useBatchStore = create<BatchState>((set, get) => ({
  isWatching: false,
  isPaused: false,
  jobs: [],
  workspacePath: '',

  setWorkspacePath: (path: string) => {
    set({ workspacePath: path });
  },

  startWatching: async () => {
    let wsPath = get().workspacePath;
    if (!wsPath) {
      wsPath = await getSetting<string>('workspacePath', '');
      if (!wsPath) throw new Error('Workspace path not configured');
      set({ workspacePath: wsPath });
    }

    // Check if already running
    const running = await invoke<boolean>('batch_is_running');
    if (running) {
      set({ isWatching: true });
      return;
    }

    await invoke('batch_start_watching', { workspacePath: wsPath });
    set({ isWatching: true, isPaused: false });

    // Refresh job list after starting
    await get().refreshJobs();
  },

  stopWatching: async () => {
    await invoke('batch_stop_watching');
    set({ isWatching: false, isPaused: false });
  },

  refreshJobs: async () => {
    let wsPath = get().workspacePath;
    if (!wsPath) {
      wsPath = await getSetting<string>('workspacePath', '');
      if (!wsPath) return;
      set({ workspacePath: wsPath });
    }

    try {
      const result = await invoke<{ success: boolean; jobs: BatchJob[] }>('batch_get_jobs', {
        workspacePath: wsPath,
      });
      if (result.success && result.jobs) {
        set({ jobs: result.jobs });
      }
    } catch (err) {
      console.error('Failed to refresh batch jobs:', err);
    }
  },

  deleteJob: async (jobId: string) => {
    const wsPath = get().workspacePath;
    if (!wsPath) return;

    await invoke('batch_delete_job', { workspacePath: wsPath, jobId });
    // Remove from local state immediately
    set((state) => ({
      jobs: state.jobs.filter((j) => j.id !== jobId),
    }));
  },

  initListener: async () => {
    const unlisten = await listen<any>('batch_event', (event) => {
      const data = event.payload;

      if (data.type === 'batch_status') {
        set({
          isWatching: data.running ?? false,
          isPaused: data.paused ?? false,
        });
      } else if (data.type === 'job_update') {
        set((state) => {
          const jobIndex = state.jobs.findIndex((j) => j.id === data.job_id);
          if (jobIndex === -1) {
            // New job we don't know about yet — refresh
            get().refreshJobs();
            return state;
          }

          const updatedJobs = [...state.jobs];
          updatedJobs[jobIndex] = {
            ...updatedJobs[jobIndex],
            status: data.status ?? updatedJobs[jobIndex].status,
            progress_percent: data.progress ?? updatedJobs[jobIndex].progress_percent,
            progress_stage: data.stage ?? updatedJobs[jobIndex].progress_stage,
            output_file: data.output_file ?? updatedJobs[jobIndex].output_file,
            error_message: data.error ?? updatedJobs[jobIndex].error_message,
          };
          return { jobs: updatedJobs };
        });
      } else if (data.type === 'job_created') {
        // Refresh to get the full job data
        get().refreshJobs();
      }
    });

    return unlisten;
  },
}));
