import { create } from 'zustand';
import { invoke } from '@tauri-apps/api/core';

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export interface CMContent {
  id: string;
  file_path: string;
  file_name: string;
  type: 'longform' | 'short';
  source: string;
  duration_seconds: number;
  file_size_bytes: number;
  status: string;
  transcript: string | null;
  classification: CMClassification | null;
  metadata: CMMetadata | null;
  account_id: string | null;
  scheduled_at: string | null;
  uploaded_at: string | null;
  youtube_video_id: string | null;
  error_message: string | null;
  created_at: string;
}

export interface CMClassification {
  topic: string;
  energy: number;
  virality: number;
  tags: string[];
  time_sensitive: boolean;
  summary: string;
}

export interface CMMetadata {
  title_clickbait: string;
  title_descriptive: string;
  title_balanced: string;
  description: string;
  tags: string[];
  pinned_comment: string;
  category: string;
}

export interface CMScheduleRules {
  id: string;
  account_id: string;
  max_longs_per_day: number;
  max_shorts_per_day: number;
  preferred_long_times: string[];
  preferred_short_times: string[];
  jitter_minutes: number;
  topics: string[];
}

export interface CMAccount {
  id: string;
  name: string;
  platform: string;
  profile_path: string | null;
  channel_url: string;
  status: string;
  daily_upload_cap: number;
  description_append?: string;
  last_login_at: string | null;
  created_at: string;
  schedule_rules?: CMScheduleRules | null;
}

export interface CMUploadJob {
  id: string;
  content_id: string;
  account_id: string;
  status: string;
  current_step: string | null;
  last_success_step: string | null;
  retry_count: number;
  max_retries: number;
  artifact_path: string | null;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface CMChannelAnalytics {
  account_id: string;
  account_name: string;
  channel_url: string;
  subscribers: number;
  total_views: number;
  views_28d: number;
  watch_time_hours_28d: number;
  subscribers_28d: number;
  avg_view_duration_seconds: number;
  avg_percentage_viewed_28d: number;
  engaged_views_28d: number;
  videos_added_28d: number;
  impressions_28d: number;
  ctr_28d: number;
  stayed_to_watch_28d: number;
  unique_viewers_28d: number;
  avg_views_per_viewer_28d: number;
  new_viewers_28d: number;
  returning_viewers_28d: number;
  casual_viewers_28d: number;
  regular_viewers_28d: number;
  top_topics: string[];
  audience_demographics: Record<string, any>;
  scraped_at: string | null;
  content_scheduled: number;
}

export interface CMInsight {
  type: 'opportunity' | 'warning' | 'urgent' | 'performance';
  title: string;
  message: string;
  priority: 'low' | 'medium' | 'high' | 'urgent';
  action: string;
}

export interface CMChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  context_snapshot: string | null;
  created_at: string;
}

export interface CMMemory {
  id: string;
  type: 'preference' | 'strategy' | 'fact' | 'insight' | 'goal';
  content: string;
  source: string;
  confidence: number;
  created_at: string;
  updated_at: string;
}

export interface CMNotification {
  id: string;
  source: string;
  title: string;
  message: string;
  priority: string;
  read: number;
  action_type: string | null;
  action_data: string | null;
  created_at: string;
}

export interface CMStats {
  total_content: number;
  total_accounts: number;
  total_jobs: number;
  content_by_status: Record<string, number>;
  content_by_type: Record<string, number>;
  jobs_by_status: Record<string, number>;
}

// Sub-view within the Content Manager tab
export type CMSubView = 'operations' | 'inventory' | 'schedule' | 'upload_queue' | 'analytics' | 'accounts' | 'strategist';

// ---------------------------------------------------------------------------
// Store
// ---------------------------------------------------------------------------

interface ContentManagerState {
  // Data
  content: CMContent[];
  accounts: CMAccount[];
  uploadJobs: CMUploadJob[];
  insights: CMInsight[];
  channelAnalytics: CMChannelAnalytics[];
  stats: CMStats | null;

  // Strategist
  chatMessages: CMChatMessage[];
  memories: CMMemory[];
  notifications: CMNotification[];
  chatLoading: boolean;

  // UI state
  activeSubView: CMSubView;
  isLoading: boolean;
  error: string | null;
  workerRunning: boolean;
  batchEditorRunning: boolean;
  sfBatchRunning: boolean;
  telegramBotRunning: boolean;

  // Actions
  setSubView: (view: CMSubView) => void;
  loadContent: (workspacePath: string, filters?: Record<string, string>) => Promise<void>;
  loadAccounts: (workspacePath: string) => Promise<void>;
  loadUploadJobs: (workspacePath: string) => Promise<void>;
  loadStats: (workspacePath: string) => Promise<void>;
  loadAll: (workspacePath: string) => Promise<void>;

  scanContent: (workspacePath: string) => Promise<number>;
  deleteContent: (workspacePath: string, contentId: string) => Promise<void>;
  classifyContent: (workspacePath: string, contentId: string) => Promise<void>;
  classifyAll: (workspacePath: string) => Promise<void>;
  generateMetadata: (workspacePath: string, contentId: string) => Promise<void>;
  scheduleContent: (workspacePath: string, contentId: string, accountId?: string) => Promise<void>;
  autoSchedule: (workspacePath: string) => Promise<void>;
  runCycle: (workspacePath: string) => Promise<void>;

  addAccount: (workspacePath: string, name: string, channelUrl?: string) => Promise<void>;
  deleteAccount: (workspacePath: string, accountId: string) => Promise<void>;
  connectAccount: (workspacePath: string, accountId: string) => Promise<void>;
  updateAccount: (workspacePath: string, accountId: string, fields: Record<string, string>) => Promise<void>;
  updateScheduleRules: (workspacePath: string, accountId: string, fields: Record<string, string>) => Promise<void>;
  testTelegram: (workspacePath: string) => Promise<boolean>;

  startUploadWorker: (workspacePath: string) => Promise<void>;
  stopUploadWorker: () => Promise<void>;
  resumeJob: (workspacePath: string, jobId: string) => Promise<void>;
  cancelJob: (workspacePath: string, jobId: string) => Promise<void>;

  getInsights: (workspacePath: string) => Promise<void>;
  scrapeAnalytics: (workspacePath: string) => Promise<void>;
  loadChannelAnalytics: (workspacePath: string) => Promise<void>;
  reassignContent: (workspacePath: string, contentId: string, accountId: string) => Promise<void>;
  generateMetadataAll: (workspacePath: string) => Promise<void>;
  rescheduleContent: (workspacePath: string, contentId: string, scheduledAt: string) => Promise<void>;
  uploadNow: (workspacePath: string, contentId: string) => Promise<void>;

  // Operations
  startBatchEditor: (workspacePath: string) => Promise<void>;
  stopBatchEditor: () => Promise<void>;
  startSFBatch: (workspacePath: string) => Promise<void>;
  stopSFBatch: () => Promise<void>;
  startTelegramBot: (workspacePath: string) => Promise<void>;
  stopTelegramBot: () => Promise<void>;
  checkAllServiceStatus: () => Promise<void>;

  // Strategist
  sendChat: (workspacePath: string, message: string) => Promise<string>;
  loadChatHistory: (workspacePath: string) => Promise<void>;
  loadMemories: (workspacePath: string) => Promise<void>;
  loadNotifications: (workspacePath: string) => Promise<void>;
  markNotificationRead: (workspacePath: string, notifId: string) => Promise<void>;
  proactiveCheck: (workspacePath: string) => Promise<void>;
}

// Helper to parse JSON fields in content items
function parseContentItem(raw: any): CMContent {
  const item = { ...raw };
  if (typeof item.classification === 'string') {
    try { item.classification = JSON.parse(item.classification); } catch { item.classification = null; }
  }
  if (typeof item.metadata === 'string') {
    try { item.metadata = JSON.parse(item.metadata); } catch { item.metadata = null; }
  }
  return item as CMContent;
}

// Call cm_api.py via Tauri's cm_command
async function callCMApi(workspacePath: string, command: string, args: Record<string, string> = {}): Promise<any> {
  try {
    // Tauri returns serde_json::Value directly (no need for JSON.parse)
    const result = await invoke<any>('cm_command', {
      workspacePath,
      command,
      args: Object.keys(args).length > 0 ? JSON.stringify(args) : null,
    });
    return result;
  } catch (e: any) {
    console.error(`CM command '${command}' failed:`, e);
    return { success: false, error: String(e) };
  }
}

export const useContentManagerStore = create<ContentManagerState>((set, get) => ({
  // Initial state
  content: [],
  accounts: [],
  uploadJobs: [],
  insights: [],
  channelAnalytics: [],
  stats: null,
  chatMessages: [],
  memories: [],
  notifications: [],
  chatLoading: false,
  activeSubView: 'inventory',
  isLoading: false,
  error: null,
  workerRunning: false,
  batchEditorRunning: false,
  sfBatchRunning: false,
  telegramBotRunning: false,

  setSubView: (view) => set({ activeSubView: view }),

  loadContent: async (workspacePath, filters) => {
    set({ isLoading: true, error: null });
    try {
      const result = await callCMApi(workspacePath, 'list_content', filters || {});
      if (result.success) {
        const items = (result.items || []).map(parseContentItem);
        set({ content: items });
      }
    } catch (e: any) {
      set({ error: e.message });
    } finally {
      set({ isLoading: false });
    }
  },

  loadAccounts: async (workspacePath) => {
    try {
      const result = await callCMApi(workspacePath, 'list_accounts');
      if (result.success) {
        set({ accounts: result.accounts || [] });
      }
    } catch (e: any) {
      set({ error: e.message });
    }
  },

  loadUploadJobs: async (workspacePath) => {
    try {
      const result = await callCMApi(workspacePath, 'list_jobs');
      if (result.success) {
        set({ uploadJobs: result.jobs || [] });
      }
    } catch {}
  },

  loadStats: async (workspacePath) => {
    try {
      const result = await callCMApi(workspacePath, 'stats');
      if (result.success) {
        set({ stats: result as CMStats });
      }
    } catch {}
  },

  loadAll: async (workspacePath) => {
    const { loadContent, loadAccounts, loadStats } = get();
    await Promise.all([
      loadContent(workspacePath),
      loadAccounts(workspacePath),
      loadStats(workspacePath),
    ]);
  },

  scanContent: async (workspacePath) => {
    set({ isLoading: true });
    try {
      const result = await callCMApi(workspacePath, 'scan');
      if (result.success) {
        await get().loadContent(workspacePath);
        await get().loadStats(workspacePath);
        return result.new_items || 0;
      }
    } catch {} finally {
      set({ isLoading: false });
    }
    return 0;
  },

  deleteContent: async (workspacePath, contentId) => {
    try {
      await callCMApi(workspacePath, 'delete_content', { 'content-id': contentId });
      await get().loadContent(workspacePath);
      await get().loadUploadJobs(workspacePath);
    } catch {}
  },

  classifyContent: async (workspacePath, contentId) => {
    try {
      await callCMApi(workspacePath, 'classify', { 'content-id': contentId });
      await get().loadContent(workspacePath);
    } catch {}
  },

  classifyAll: async (workspacePath) => {
    set({ isLoading: true });
    try {
      await callCMApi(workspacePath, 'classify_all');
      await get().loadContent(workspacePath);
    } catch {} finally {
      set({ isLoading: false });
    }
  },

  generateMetadata: async (workspacePath, contentId) => {
    try {
      await callCMApi(workspacePath, 'generate_metadata', { 'content-id': contentId });
      await get().loadContent(workspacePath);
    } catch {}
  },

  scheduleContent: async (workspacePath, contentId, accountId) => {
    try {
      const args: Record<string, string> = { 'content-id': contentId };
      if (accountId) args['account-id'] = accountId;
      await callCMApi(workspacePath, 'schedule', args);
      await get().loadContent(workspacePath);
    } catch {}
  },

  autoSchedule: async (workspacePath) => {
    set({ isLoading: true });
    try {
      await callCMApi(workspacePath, 'auto_schedule');
      await get().loadContent(workspacePath);
    } catch {} finally {
      set({ isLoading: false });
    }
  },

  runCycle: async (workspacePath) => {
    set({ isLoading: true });
    try {
      await callCMApi(workspacePath, 'run_cycle');
      await get().loadAll(workspacePath);
    } catch {} finally {
      set({ isLoading: false });
    }
  },

  addAccount: async (workspacePath, name, channelUrl) => {
    try {
      const args: Record<string, string> = { name };
      if (channelUrl) args['channel-url'] = channelUrl;
      await callCMApi(workspacePath, 'add_account', args);
      await get().loadAccounts(workspacePath);
    } catch {}
  },

  deleteAccount: async (workspacePath, accountId) => {
    try {
      await callCMApi(workspacePath, 'delete_account', { 'account-id': accountId });
      await get().loadAccounts(workspacePath);
    } catch {}
  },

  connectAccount: async (workspacePath, accountId) => {
    try {
      // connect_account lives in upload_api.py, use the upload command
      await invoke('cm_upload_command', {
        workspacePath,
        command: 'connect_account',
        args: JSON.stringify({ 'account-id': accountId }),
      });
      await get().loadAccounts(workspacePath);
    } catch (e) {
      console.error('Connect account failed:', e);
    }
  },

  updateAccount: async (workspacePath, accountId, fields) => {
    try {
      await callCMApi(workspacePath, 'update_account', { 'account-id': accountId, ...fields });
      await get().loadAccounts(workspacePath);
    } catch {}
  },

  updateScheduleRules: async (workspacePath, accountId, fields) => {
    try {
      await callCMApi(workspacePath, 'update_schedule_rules', { 'account-id': accountId, ...fields });
      await get().loadAccounts(workspacePath);
    } catch {}
  },

  testTelegram: async (workspacePath) => {
    try {
      const result = await callCMApi(workspacePath, 'test_telegram');
      return result.success === true;
    } catch {
      return false;
    }
  },

  startUploadWorker: async (workspacePath) => {
    try {
      await invoke('cm_upload_start', { workspacePath });
      set({ workerRunning: true });
    } catch (e) {
      console.error('Start upload worker failed:', e);
    }
  },

  stopUploadWorker: async () => {
    try {
      await invoke('cm_upload_stop');
      set({ workerRunning: false });
    } catch (e) {
      console.error('Stop upload worker failed:', e);
    }
  },

  resumeJob: async (workspacePath, jobId) => {
    try {
      await callCMApi(workspacePath, 'resume_job', { 'job-id': jobId });
      await get().loadUploadJobs(workspacePath);
    } catch {}
  },

  cancelJob: async (workspacePath, jobId) => {
    try {
      await callCMApi(workspacePath, 'cancel_job', { 'job-id': jobId });
      await get().loadUploadJobs(workspacePath);
    } catch {}
  },

  getInsights: async (workspacePath) => {
    try {
      const result = await callCMApi(workspacePath, 'get_insights');
      if (result.success) {
        set({ insights: result.insights || [] });
      }
    } catch {}
  },

  scrapeAnalytics: async (workspacePath) => {
    try {
      await callCMApi(workspacePath, 'scrape_analytics');
      await get().loadChannelAnalytics(workspacePath);
    } catch {}
  },

  loadChannelAnalytics: async (workspacePath) => {
    try {
      const result = await callCMApi(workspacePath, 'get_channel_analytics');
      if (result.success) {
        set({ channelAnalytics: result.channel_analytics || [] });
      }
    } catch {}
  },

  reassignContent: async (workspacePath, contentId, accountId) => {
    try {
      await callCMApi(workspacePath, 'reassign', { 'content-id': contentId, 'account-id': accountId });
      await get().loadContent(workspacePath);
    } catch {}
  },

  generateMetadataAll: async (workspacePath) => {
    try {
      await callCMApi(workspacePath, 'generate_metadata_all');
      await get().loadContent(workspacePath);
    } catch {}
  },

  rescheduleContent: async (workspacePath, contentId, scheduledAt) => {
    try {
      await callCMApi(workspacePath, 'reschedule', { 'content-id': contentId, 'scheduled-at': scheduledAt });
      await get().loadContent(workspacePath);
    } catch {}
  },

  uploadNow: async (workspacePath, contentId) => {
    try {
      await callCMApi(workspacePath, 'upload_now', { 'content-id': contentId });
      await get().loadContent(workspacePath);
      await get().loadUploadJobs(workspacePath);
    } catch {}
  },

  // Operations — service control
  startBatchEditor: async (workspacePath) => {
    try {
      await invoke('batch_start_watching', { workspacePath });
      set({ batchEditorRunning: true });
    } catch (e) {
      console.error('Start batch editor failed:', e);
    }
  },

  stopBatchEditor: async () => {
    try {
      await invoke('batch_stop_watching');
      set({ batchEditorRunning: false });
    } catch (e) {
      console.error('Stop batch editor failed:', e);
    }
  },

  startSFBatch: async (workspacePath) => {
    try {
      await invoke('sf_batch_start', { workspacePath });
      set({ sfBatchRunning: true });
    } catch (e) {
      console.error('Start SF batch failed:', e);
    }
  },

  stopSFBatch: async () => {
    try {
      await invoke('sf_batch_stop');
      set({ sfBatchRunning: false });
    } catch (e) {
      console.error('Stop SF batch failed:', e);
    }
  },

  startTelegramBot: async (workspacePath) => {
    try {
      await invoke('telegram_bot_start', { workspacePath });
      set({ telegramBotRunning: true });
    } catch (e) {
      console.error('Start Telegram bot failed:', e);
    }
  },

  stopTelegramBot: async () => {
    try {
      await invoke('telegram_bot_stop');
      set({ telegramBotRunning: false });
    } catch (e) {
      console.error('Stop Telegram bot failed:', e);
    }
  },

  checkAllServiceStatus: async () => {
    try {
      const [worker, editor, sfBatch, tgBot] = await Promise.all([
        invoke<boolean>('cm_upload_is_running'),
        invoke<boolean>('batch_is_running'),
        invoke<boolean>('sf_batch_is_running'),
        invoke<boolean>('telegram_bot_is_running'),
      ]);
      set({
        workerRunning: worker,
        batchEditorRunning: editor,
        sfBatchRunning: sfBatch,
        telegramBotRunning: tgBot,
      });
    } catch {}
  },

  // Strategist
  sendChat: async (workspacePath, message) => {
    // Optimistically add user message
    const userMsg: CMChatMessage = {
      id: `tmp-${Date.now()}`,
      role: 'user',
      content: message,
      context_snapshot: null,
      created_at: new Date().toISOString(),
    };
    set((s) => ({ chatMessages: [...s.chatMessages, userMsg], chatLoading: true }));

    try {
      const result = await callCMApi(workspacePath, 'chat', { message });
      if (result.success && result.response) {
        const assistantMsg: CMChatMessage = {
          id: `tmp-${Date.now()}-a`,
          role: 'assistant',
          content: result.response,
          context_snapshot: null,
          created_at: new Date().toISOString(),
        };
        set((s) => ({ chatMessages: [...s.chatMessages, assistantMsg], chatLoading: false }));

        // If notifications were generated, refresh them
        if (result.notifications?.length > 0) {
          await get().loadNotifications(workspacePath);
        }
        return result.response;
      }
    } catch {} finally {
      set({ chatLoading: false });
    }
    return '';
  },

  loadChatHistory: async (workspacePath) => {
    try {
      const result = await callCMApi(workspacePath, 'chat_history', { limit: '50' });
      if (result.success) {
        set({ chatMessages: result.messages || [] });
      }
    } catch {}
  },

  loadMemories: async (workspacePath) => {
    try {
      const result = await callCMApi(workspacePath, 'get_memories');
      if (result.success) {
        set({ memories: result.memories || [] });
      }
    } catch {}
  },

  loadNotifications: async (workspacePath) => {
    try {
      const result = await callCMApi(workspacePath, 'get_notifications');
      if (result.success) {
        set({ notifications: result.notifications || [] });
      }
    } catch {}
  },

  markNotificationRead: async (workspacePath, notifId) => {
    try {
      await callCMApi(workspacePath, 'mark_read', { 'notification-id': notifId });
      set((s) => ({
        notifications: s.notifications.map((n) =>
          n.id === notifId ? { ...n, read: 1 } : n
        ),
      }));
    } catch {}
  },

  proactiveCheck: async (workspacePath) => {
    try {
      const result = await callCMApi(workspacePath, 'proactive_check');
      if (result.success && result.count > 0) {
        await get().loadNotifications(workspacePath);
      }
    } catch {}
  },
}));
