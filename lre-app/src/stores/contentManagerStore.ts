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
  cross_post_results: string | null;  // JSON of cross-platform results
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
  // Cross-platform posting
  cross_post?: {
    tiktok?: boolean;
    tiktok_profile?: string;
    instagram?: boolean;
    instagram_profile?: string;
  };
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

export interface ResearchCandidate {
  id: string;
  run_id: string;
  mode: string;
  platform: string;
  source_url: string;
  source_title: string;
  source_channel: string;
  source_duration_seconds: number;
  source_views: number;
  source_published_at: string | null;
  median_views: number;
  outlier_multiplier: number;
  reaction_potential: number | null;
  goldilocks_score: number | null;
  gemini_brief: Record<string, any> | null;
  viral_prediction: {
    score: number;
    potential: string;
    factors: string[];
    recommendations: string[];
  } | null;
  status: string;
  queue_position: number | null;
  target_account_id: string | null;
  content_id: string | null;
  created_at: string;
}

export interface ResearchRun {
  id: string;
  mode: string;
  queries: string;
  account_id: string | null;
  total_found: number;
  total_passed: number;
  total_new: number;
  status: string;
  created_at: string;
  platform_results?: Record<string, { count?: number; error?: string }>;
}

export interface ResearchSession {
  id: string;
  session_type: string;
  marker_file_path: string;
  video_file_path: string;
  candidate_count: number;
  kept_count: number;
  skipped_count: number;
  status: string;
  started_at?: string | null;
  completed_at?: string | null;
  error_message?: string | null;
  created_at: string;
}

export interface Reactor {
  id: string;
  handle: string;
  name: string;
  pillar: string;
  status: string;
  last_scanned_at: string | null;
  created_at: string;
}

export interface VipChannel {
  id: string;
  channel_id: string;
  channel_name: string;
  channel_url: string | null;
  discovered_via: string | null;
  hit_count: number;
  last_hit_at: string | null;
  created_at: string;
}

export interface BlacklistEntry {
  source_url: string;
  source_channel: string;
  reason: string;
  created_at: string;
}

// Sub-view within the Content Manager tab
export type CMSubView = 'operations' | 'inventory' | 'schedule' | 'upload_queue' | 'analytics' | 'accounts' | 'cross_post_profiles' | 'strategist' | 'research' | 'swipe_file' | 'vip_management';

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

  // Research
  researchCandidates: ResearchCandidate[];
  researchRuns: ResearchRun[];
  researchSessions: ResearchSession[];
  researchLoading: boolean;
  researchProgress: { stage: string; message: string; updated_at: string } | null;

  // VIP Management
  reactors: Reactor[];
  vipChannels: VipChannel[];
  blacklist: BlacklistEntry[];
  vipLoading: boolean;
  interceptRunning: boolean;
  deepSearchEnabled: boolean;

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
  researchRecording: boolean;
  researchMarkerPath: string | null;
  researchSessionId: string | null;
  researchQueueFile: string | null;
  researchQueueCount: number;
  viralPredictions: Record<string, { score: number; potential: string; factors: string[]; recommendations: string[] }>;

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

  // Research
  loadResearchCandidates: (workspacePath: string, filters?: Record<string, string>) => Promise<void>;
  loadResearchRuns: (workspacePath: string) => Promise<void>;
  loadResearchSessions: (workspacePath: string) => Promise<void>;
  runResearch: (workspacePath: string, mode: string, queries: string, accountId?: string) => Promise<void>;
  generateBriefs: (workspacePath: string, runId?: string) => Promise<void>;
  approveCandidate: (workspacePath: string, candidateId: string) => Promise<void>;
  queueCandidate: (workspacePath: string, candidateId: string, queueStatus?: string) => Promise<void>;
  rejectCandidate: (workspacePath: string, candidateId: string, notes?: string) => Promise<void>;
  buildResearchQueue: (workspacePath: string, sessionType: string, limit?: number) => Promise<{ queueFile: string | null; count: number }>;
  startResearchRecording: (workspacePath: string, sessionType: string, queueFile?: string) => Promise<void>;
  stopResearchRecording: (workspacePath?: string) => Promise<void>;
  checkResearchRecordingStatus: () => Promise<void>;
  runResearchPillared: (workspacePath: string, mode: string, accountId?: string, deepSearch?: boolean, minDuration?: string, maxDuration?: string, minViews?: string) => Promise<void>;
  setDeepSearchEnabled: (enabled: boolean) => void;
  deleteCandidate: (workspacePath: string, candidateId: string) => Promise<void>;

  // VIP Management
  loadReactors: (workspacePath: string) => Promise<void>;
  addReactor: (workspacePath: string, handle: string, name: string, pillar: string) => Promise<void>;
  deleteReactor: (workspacePath: string, reactorId: string) => Promise<void>;
  loadVipChannels: (workspacePath: string) => Promise<void>;
  addVipChannel: (workspacePath: string, channelId: string, channelName: string, channelUrl?: string) => Promise<void>;
  deleteVipChannel: (workspacePath: string, vipId: string) => Promise<void>;
  purgeCandidates: (workspacePath: string, maxAgeDays?: number) => Promise<{ purged: number }>;
  runIntercept: (workspacePath: string) => Promise<{ reactors_scanned: number; channels_discovered: number; channels_bumped: number } | null>;
  
  // Blacklist Management
  loadBlacklist: (workspacePath: string) => Promise<void>;
  addBlacklistEntry: (workspacePath: string, sourceUrl: string, sourceChannel?: string, reason?: string) => Promise<boolean>;
  removeBlacklistEntry: (workspacePath: string, sourceUrl: string) => Promise<boolean>;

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
  researchCandidates: [],
  researchRuns: [],
  researchSessions: [],
  researchLoading: false,
  researchProgress: null,
  reactors: [],
  vipChannels: [],
  blacklist: [],
  vipLoading: false,
  interceptRunning: false,
  deepSearchEnabled: false,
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
  researchRecording: false,
  researchMarkerPath: null,
  researchSessionId: null,
  researchQueueFile: null,
  researchQueueCount: 0,
  viralPredictions: {},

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
    } catch { }
  },

  loadStats: async (workspacePath) => {
    try {
      const result = await callCMApi(workspacePath, 'stats');
      if (result.success) {
        set({ stats: result as CMStats });
      }
    } catch { }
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
    } catch { } finally {
      set({ isLoading: false });
    }
    return 0;
  },

  deleteContent: async (workspacePath, contentId) => {
    try {
      await callCMApi(workspacePath, 'delete_content', { 'content-id': contentId });
      await get().loadContent(workspacePath);
      await get().loadUploadJobs(workspacePath);
    } catch { }
  },

  classifyContent: async (workspacePath, contentId) => {
    try {
      await callCMApi(workspacePath, 'classify', { 'content-id': contentId });
      await get().loadContent(workspacePath);
    } catch { }
  },

  classifyAll: async (workspacePath) => {
    set({ isLoading: true });
    try {
      await callCMApi(workspacePath, 'classify_all');
      await get().loadContent(workspacePath);
    } catch { } finally {
      set({ isLoading: false });
    }
  },

  generateMetadata: async (workspacePath, contentId) => {
    try {
      await callCMApi(workspacePath, 'generate_metadata', { 'content-id': contentId });
      await get().loadContent(workspacePath);
    } catch { }
  },

  scheduleContent: async (workspacePath, contentId, accountId) => {
    try {
      const args: Record<string, string> = { 'content-id': contentId };
      if (accountId) args['account-id'] = accountId;
      await callCMApi(workspacePath, 'schedule', args);
      await get().loadContent(workspacePath);
    } catch { }
  },

  autoSchedule: async (workspacePath) => {
    set({ isLoading: true });
    try {
      await callCMApi(workspacePath, 'auto_schedule');
      await get().loadContent(workspacePath);
    } catch { } finally {
      set({ isLoading: false });
    }
  },

  runCycle: async (workspacePath) => {
    set({ isLoading: true });
    try {
      await callCMApi(workspacePath, 'run_cycle');
      await get().loadAll(workspacePath);
    } catch { } finally {
      set({ isLoading: false });
    }
  },

  addAccount: async (workspacePath, name, channelUrl) => {
    try {
      const args: Record<string, string> = { name };
      if (channelUrl) args['channel-url'] = channelUrl;
      await callCMApi(workspacePath, 'add_account', args);
      await get().loadAccounts(workspacePath);
    } catch { }
  },

  deleteAccount: async (workspacePath, accountId) => {
    try {
      await callCMApi(workspacePath, 'delete_account', { 'account-id': accountId });
      await get().loadAccounts(workspacePath);
    } catch { }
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
    } catch { }
  },

  updateScheduleRules: async (workspacePath, accountId, fields) => {
    try {
      await callCMApi(workspacePath, 'update_schedule_rules', { 'account-id': accountId, ...fields });
      await get().loadAccounts(workspacePath);
    } catch { }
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
    } catch { }
  },

  cancelJob: async (workspacePath, jobId) => {
    try {
      await callCMApi(workspacePath, 'cancel_job', { 'job-id': jobId });
      await get().loadUploadJobs(workspacePath);
    } catch { }
  },

  getInsights: async (workspacePath) => {
    try {
      const result = await callCMApi(workspacePath, 'get_insights');
      if (result.success) {
        set({ insights: result.insights || [] });
      }
    } catch { }
  },

  scrapeAnalytics: async (workspacePath) => {
    try {
      await callCMApi(workspacePath, 'scrape_analytics');
      await get().loadChannelAnalytics(workspacePath);
    } catch { }
  },

  loadChannelAnalytics: async (workspacePath) => {
    try {
      const result = await callCMApi(workspacePath, 'get_channel_analytics');
      if (result.success) {
        set({ channelAnalytics: result.channel_analytics || [] });
      }
    } catch { }
  },

  reassignContent: async (workspacePath, contentId, accountId) => {
    try {
      await callCMApi(workspacePath, 'reassign', { 'content-id': contentId, 'account-id': accountId });
      await get().loadContent(workspacePath);
    } catch { }
  },

  generateMetadataAll: async (workspacePath) => {
    try {
      await callCMApi(workspacePath, 'generate_metadata_all');
      await get().loadContent(workspacePath);
    } catch { }
  },

  rescheduleContent: async (workspacePath, contentId, scheduledAt) => {
    try {
      await callCMApi(workspacePath, 'reschedule', { 'content-id': contentId, 'scheduled-at': scheduledAt });
      await get().loadContent(workspacePath);
    } catch { }
  },

  uploadNow: async (workspacePath, contentId) => {
    try {
      await callCMApi(workspacePath, 'upload_now', { 'content-id': contentId });
      await get().loadContent(workspacePath);
      await get().loadUploadJobs(workspacePath);
    } catch { }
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
      const [worker, editor, sfBatch, tgBot, researchRec] = await Promise.all([
        invoke<boolean>('cm_upload_is_running'),
        invoke<boolean>('batch_is_running'),
        invoke<boolean>('sf_batch_is_running'),
        invoke<boolean>('telegram_bot_is_running'),
        invoke<boolean>('research_hotkey_is_running'),
      ]);
      set({
        workerRunning: worker,
        batchEditorRunning: editor,
        sfBatchRunning: sfBatch,
        telegramBotRunning: tgBot,
        researchRecording: researchRec,
      });
    } catch { }
  },

  // Research
  loadResearchCandidates: async (workspacePath, filters) => {
    set({ researchLoading: true });
    try {
      const result = await callCMApi(workspacePath, 'research_list', filters || {});
      if (result.success) {
        const candidates = (result.candidates || []).map((c: any) => {
          if (typeof c.gemini_brief === 'string') {
            try { c.gemini_brief = JSON.parse(c.gemini_brief); } catch { c.gemini_brief = null; }
          }
          return c;
        });
        set({ researchCandidates: candidates });
        
        // Also load viral predictions
        const predResult = await callCMApi(workspacePath, 'get_viral_predictions', {});
        if (predResult.success && predResult.predictions) {
          const predictions: Record<string, any> = {};
          for (const p of predResult.predictions) {
            predictions[p.candidate_id] = {
              score: p.score,
              potential: p.potential,
              factors: p.factors || [],
              recommendations: p.recommendations || []
            };
          }
          set({ viralPredictions: predictions });
        }
      }
    } catch { } finally {
      set({ researchLoading: false });
    }
  },

  loadResearchRuns: async (workspacePath) => {
    try {
      const result = await callCMApi(workspacePath, 'research_runs');
      if (result.success) {
        set({ researchRuns: result.runs || [] });
      }
    } catch { }
  },

  loadResearchSessions: async (workspacePath) => {
    try {
      const result = await callCMApi(workspacePath, 'research_sessions', { limit: '20' });
      if (result.success) {
        set({ researchSessions: result.sessions || [] });
      }
    } catch { }
  },

  runResearch: async (workspacePath, mode, queries, accountId) => {
    set({ researchLoading: true, researchProgress: null });

    // Start polling for progress
    const pollInterval = setInterval(async () => {
      try {
        const res = await callCMApi(workspacePath, 'read_file', { path: 'research_progress.json' });
        if (res.success && res.content) {
          set({ researchProgress: res.content });
        }
      } catch { }
    }, 1000);

    try {
      const args: Record<string, string> = { mode, queries };
      if (accountId) args['account-id'] = accountId;
      await callCMApi(workspacePath, 'research_run', args);
      await get().loadResearchCandidates(workspacePath);
      await get().loadResearchRuns(workspacePath);
    } catch { } finally {
      clearInterval(pollInterval);
      set({ researchLoading: false, researchProgress: null });
    }
  },

  runResearchPillared: async (workspacePath, mode, accountId, deepSearch, minDuration, maxDuration, minViews) => {
    set({ researchLoading: true, researchProgress: null });

    // Start polling for progress
    const pollInterval = setInterval(async () => {
      try {
        const res = await callCMApi(workspacePath, 'read_file', { path: 'research_progress.json' });
        if (res.success && res.content) {
          set({ researchProgress: res.content });
        }
      } catch { }
    }, 1000);

    try {
      const args: Record<string, string> = { mode };
      if (accountId) args['account-id'] = accountId;
      if (deepSearch === false) {
        args['no-deep'] = 'true';
      }
      if (minDuration) args['min-duration'] = minDuration;
      if (maxDuration) args['max-duration'] = maxDuration;
      if (minViews) args['min-views'] = minViews;
      await callCMApi(workspacePath, 'research_pillared', args);
      await get().loadResearchCandidates(workspacePath);
      await get().loadResearchRuns(workspacePath);
    } catch { } finally {
      clearInterval(pollInterval);
      set({ researchLoading: false, researchProgress: null });
    }
  },

  setDeepSearchEnabled: (enabled) => set({ deepSearchEnabled: enabled }),

  generateBriefs: async (workspacePath, runId) => {
    set({ researchLoading: true });
    try {
      const args: Record<string, string> = {};
      if (runId) args['run-id'] = runId;
      await callCMApi(workspacePath, 'research_briefs', args);
      await get().loadResearchCandidates(workspacePath);
    } catch { } finally {
      set({ researchLoading: false });
    }
  },

  approveCandidate: async (workspacePath, candidateId) => {
    try {
      await callCMApi(workspacePath, 'research_approve', { 'candidate-id': candidateId });
      await get().loadResearchCandidates(workspacePath);
    } catch { }
  },

  rejectCandidate: async (workspacePath, candidateId, notes) => {
    try {
      const args: Record<string, string> = { 'candidate-id': candidateId };
      if (notes) args['notes'] = notes;
      await callCMApi(workspacePath, 'research_reject', args);
      await get().loadResearchCandidates(workspacePath);
    } catch { }
  },

  queueCandidate: async (workspacePath, candidateId, queueStatus) => {
    try {
      const args: Record<string, string> = { 'candidate-id': candidateId };
      if (queueStatus) args['queue-status'] = queueStatus;
      await callCMApi(workspacePath, 'research_queue', args);
      await get().loadResearchCandidates(workspacePath);
    } catch { }
  },

  deleteCandidate: async (workspacePath, candidateId) => {
    try {
      await callCMApi(workspacePath, 'research_delete', { 'delete-id': candidateId });
      // update list locally immediately or reload
      const current = get().researchCandidates;
      set({ researchCandidates: current.filter(c => c.id !== candidateId) });
    } catch { }
  },

  // VIP Management

  buildResearchQueue: async (workspacePath, sessionType, limit = 100) => {
    try {
      const result = await callCMApi(workspacePath, 'research_build_queue', {
        'session-type': sessionType,
        limit: String(limit),
      });
      if (result.success) {
        const queueFile = result.queue_file || null;
        const count = Number(result.count || 0);
        set({ researchQueueFile: queueFile, researchQueueCount: count });
        return { queueFile, count };
      }
    } catch { }
    set({ researchQueueFile: null, researchQueueCount: 0 });
    return { queueFile: null, count: 0 };
  },

  startResearchRecording: async (workspacePath, sessionType, queueFile) => {
    try {
      let resolvedQueueFile = queueFile || '';
      let queueCount = get().researchQueueCount || 0;

      if (!resolvedQueueFile) {
        const built = await get().buildResearchQueue(workspacePath, sessionType, 100);
        resolvedQueueFile = built.queueFile || '';
        queueCount = built.count;
      }

      const markerPath = await invoke<string>('research_start_hotkey_logger', {
        workspacePath,
        sessionType,
        queueFile: resolvedQueueFile || null,
      });

      let sessionId: string | null = null;
      const sessionResult = await callCMApi(workspacePath, 'research_session_start', {
        'session-type': sessionType,
        'marker-file-path': markerPath,
      });
      if (sessionResult.success) {
        sessionId = sessionResult.session_id || null;
      }

      set({
        researchRecording: true,
        researchMarkerPath: markerPath,
        researchSessionId: sessionId,
        researchQueueFile: resolvedQueueFile || null,
        researchQueueCount: queueCount,
      });
      await get().loadResearchSessions(workspacePath);
    } catch (e) {
      console.error('Start research recording failed:', e);
    }
  },

  stopResearchRecording: async (workspacePath) => {
    const { researchSessionId } = get();
    try {
      await invoke('research_stop_hotkey_logger');

      if (workspacePath && researchSessionId) {
        await callCMApi(workspacePath, 'research_session_stop', {
          'session-id': researchSessionId,
          'session-status': 'complete',
        });
      }

      set({
        researchRecording: false,
        researchMarkerPath: null,
        researchSessionId: null,
      });

      if (workspacePath) {
        await get().loadResearchSessions(workspacePath);
      }
    } catch (e) {
      console.error('Stop research recording failed:', e);
    }
  },

  checkResearchRecordingStatus: async () => {
    try {
      const running = await invoke<boolean>('research_hotkey_is_running');
      set({ researchRecording: running });
    } catch { }
  },

  purgeCandidates: async (workspacePath, maxAgeDays = 14) => {
    try {
      const result = await callCMApi(workspacePath, 'research_purge', { 'max-age-days': String(maxAgeDays) });
      await get().loadResearchCandidates(workspacePath);
      return { purged: (result as any)?.purged || 0 };
    } catch { }
    return { purged: 0 };
  },

  loadBlacklist: async (workspacePath) => {
    try {
      const result = await callCMApi(workspacePath, 'research_blacklist_list', { limit: '100' });
      set({ blacklist: (result as any)?.entries || [] });
      
      // If blacklist is empty, initialize with defaults
      if (!(result as any)?.entries || (result as any).entries.length === 0) {
        await callCMApi(workspacePath, 'research_blacklist_initialize', {});
        // Reload after initialization
        const initResult = await callCMApi(workspacePath, 'research_blacklist_list', { limit: '100' });
        set({ blacklist: (initResult as any)?.entries || [] });
      }
    } catch { }
  },

  addBlacklistEntry: async (workspacePath, sourceUrl, sourceChannel = '', reason = '') => {
    try {
      const result = await callCMApi(workspacePath, 'research_blacklist_add', {
        'source-url': sourceUrl,
        'source-channel': sourceChannel,
        'reason': reason,
      });
      await get().loadBlacklist(workspacePath);
      return (result as any)?.success || false;
    } catch { }
    return false;
  },

  removeBlacklistEntry: async (workspacePath, sourceUrl) => {
    try {
      const result = await callCMApi(workspacePath, 'research_blacklist_remove', {
        'source-url': sourceUrl,
      });
      await get().loadBlacklist(workspacePath);
      return (result as any)?.success || false;
    } catch { }
    return false;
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

        // If actions were executed, refresh content + jobs so UI updates
        const actions = result.actions_executed || [];
        if (actions.length > 0) {
          await get().loadContent(workspacePath);
          await get().loadUploadJobs(workspacePath);
          await get().loadStats(workspacePath);

          const hasResearchActions = actions.some((a: any) => [
            'run_research',
            'approve_candidate',
            'reject_candidate',
            'queue_candidate',
            'build_research_queue',
            'start_research_session',
            'stop_research_session',
          ].includes(a.action));

          if (hasResearchActions) {
            await get().loadResearchCandidates(workspacePath);
            await get().loadResearchRuns(workspacePath);
            await get().loadResearchSessions(workspacePath);
          }
        }

        // If notifications were generated, refresh them
        if (result.notifications?.length > 0) {
          await get().loadNotifications(workspacePath);
        }
        return result.response;
      }
    } catch { } finally {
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
    } catch { }
  },

  loadMemories: async (workspacePath) => {
    try {
      const result = await callCMApi(workspacePath, 'get_memories');
      if (result.success) {
        set({ memories: result.memories || [] });
      }
    } catch { }
  },

  loadNotifications: async (workspacePath) => {
    try {
      const result = await callCMApi(workspacePath, 'get_notifications');
      if (result.success) {
        set({ notifications: result.notifications || [] });
      }
    } catch { }
  },

  markNotificationRead: async (workspacePath, notifId) => {
    try {
      await callCMApi(workspacePath, 'mark_read', { 'notification-id': notifId });
      set((s) => ({
        notifications: s.notifications.map((n) =>
          n.id === notifId ? { ...n, read: 1 } : n
        ),
      }));
    } catch { }
  },

  proactiveCheck: async (workspacePath) => {
    try {
      const result = await callCMApi(workspacePath, 'proactive_check');
      if (result.success && result.count > 0) {
        await get().loadNotifications(workspacePath);
      }
    } catch { }
  },

  // VIP Management
  loadReactors: async (workspacePath) => {
    set({ vipLoading: true });
    try {
      const result = await callCMApi(workspacePath, 'vip_list_reactors');
      if (result.success) {
        set({ reactors: result.reactors || [] });
      }
    } catch { }
    set({ vipLoading: false });
  },

  addReactor: async (workspacePath, handle, name, pillar) => {
    try {
      await callCMApi(workspacePath, 'vip_add_reactor', { handle, name, pillar });
      await get().loadReactors(workspacePath);
    } catch { }
  },

  deleteReactor: async (workspacePath, reactorId) => {
    try {
      await callCMApi(workspacePath, 'vip_delete_reactor', { 'reactor-id': reactorId });
      set((s) => ({ reactors: s.reactors.filter((r) => r.id !== reactorId) }));
    } catch { }
  },

  loadVipChannels: async (workspacePath) => {
    set({ vipLoading: true });
    try {
      const result = await callCMApi(workspacePath, 'vip_list_channels');
      if (result.success) {
        set({ vipChannels: result.channels || [] });
      }
    } catch { }
    set({ vipLoading: false });
  },

  addVipChannel: async (workspacePath, channelId, channelName, channelUrl) => {
    try {
      await callCMApi(workspacePath, 'vip_add_channel', {
        'channel-id': channelId,
        'channel-name': channelName,
        ...(channelUrl ? { 'channel-url': channelUrl } : {}),
      });
      await get().loadVipChannels(workspacePath);
    } catch { }
  },

  deleteVipChannel: async (workspacePath, vipId) => {
    try {
      await callCMApi(workspacePath, 'vip_delete_channel', { 'vip-id': vipId });
      set((s) => ({ vipChannels: s.vipChannels.filter((c) => c.id !== vipId) }));
    } catch { }
  },

  runIntercept: async (workspacePath) => {
    set({ interceptRunning: true });
    try {
      const result = await callCMApi(workspacePath, 'vip_run_intercept');
      if (result.success) {
        // Reload both lists after intercept
        await get().loadReactors(workspacePath);
        await get().loadVipChannels(workspacePath);
        return {
          reactors_scanned: result.reactors_scanned || 0,
          channels_discovered: result.channels_discovered || 0,
          channels_bumped: result.channels_bumped || 0,
        };
      }
      return null;
    } catch {
      return null;
    } finally {
      set({ interceptRunning: false });
    }
  },
}));
