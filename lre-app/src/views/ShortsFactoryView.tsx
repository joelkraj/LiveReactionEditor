import { useEffect, useState } from 'react';
import { open } from '@tauri-apps/plugin-dialog';
import { invoke } from '@tauri-apps/api/core';
import { listen, type UnlistenFn } from '@tauri-apps/api/event';
import { useShortsFactoryStore } from '../stores/shortsFactoryStore';
import { getSetting } from '../lib/store';
import { SessionList } from '../components/ShortsFactory/SessionList';
import { ClipGrid } from '../components/ShortsFactory/ClipGrid';
import { FactorySettings } from '../components/ShortsFactory/FactorySettings';
import { EnhancedSettings } from '../components/ShortsFactory/EnhancedSettings';

export default function ShortsFactoryView() {
  const {
    sessions,
    selectedSessionId,
    clips,
    selectedClipIds,
    status,
    progress,
    error,
    batchRunning,
    batchJobs,
    loadSessions,
    analyzeSession,
    deleteSession,
    selectSession,
    loadClips,
    toggleClipSelection,
    selectAllClips,
    deselectAllClips,
    exportSelectedClips,
    startBatchAutomation,
    stopBatchAutomation,
    checkBatchStatus,
    loadBatchJobs,
  } = useShortsFactoryStore();

  const [workspacePath, setWorkspacePath] = useState('');
  const [micTrack, setMicTrack] = useState(0);
  const [desktopTrack, setDesktopTrack] = useState(1);
  const [micVolume, setMicVolume] = useState(1.0);
  const [desktopVolume, setDesktopVolume] = useState(0.8);

  // Hotkey logger state
  const [hotkeyRunning, setHotkeyRunning] = useState(false);
  const [sessionName, setSessionName] = useState('');
  const [markerFilePath, setMarkerFilePath] = useState('');

  // Load workspace path and sessions on mount
  useEffect(() => {
    async function init() {
      const wsPath = await getSetting<string>('workspacePath', '');
      if (wsPath) {
        setWorkspacePath(wsPath);
        await loadSessions(wsPath);
      }
    }
    init();
  }, [loadSessions]);

  // Load clips when session is selected
  useEffect(() => {
    if (workspacePath && selectedSessionId) {
      loadClips(workspacePath, selectedSessionId);
    }
  }, [workspacePath, selectedSessionId, loadClips]);

  const handleAnalyze = async () => {
    if (!workspacePath) return;

    try {
      const selected = await open({
        multiple: false,
        filters: [{ name: 'Video', extensions: ['mp4', 'mkv', 'mov', 'avi', 'webm'] }],
      });

      if (selected) {
        await analyzeSession(workspacePath, selected as string, micTrack, desktopTrack);
      }
    } catch (err) {
      console.error('File selection error:', err);
    }
  };

  const handleExport = async () => {
    if (!workspacePath || !selectedSessionId || selectedClipIds.size === 0) return;
    await exportSelectedClips(
      workspacePath,
      selectedSessionId,
      micTrack,
      desktopTrack,
      micVolume,
      desktopVolume,
    );
  };

  const handleSelectSession = (id: string) => {
    selectSession(id);
    if (workspacePath) {
      loadClips(workspacePath, id);
    }
  };

  const handleDeleteSession = async (id: string) => {
    if (workspacePath) {
      await deleteSession(workspacePath, id);
    }
  };

  // Hotkey logger handlers
  const handleStartHotkeys = async () => {
    if (!workspacePath || !sessionName.trim()) return;
    try {
      const result = await invoke<string>('sf_start_hotkey_logger', {
        workspacePath,
        sessionName: sessionName.trim(),
      });
      setMarkerFilePath(result);
      setHotkeyRunning(true);
    } catch (e) {
      console.error('Failed to start hotkey logger:', e);
    }
  };

  const handleStopHotkeys = async () => {
    try {
      await invoke('sf_stop_hotkey_logger');
      setHotkeyRunning(false);
    } catch (e) {
      console.error('Failed to stop hotkey logger:', e);
    }
  };

  // Check hotkey status on mount
  useEffect(() => {
    invoke<boolean>('sf_hotkey_is_running').then(setHotkeyRunning).catch(() => {});
  }, []);

  // Check batch automation status on mount + load jobs
  useEffect(() => {
    checkBatchStatus();
    if (workspacePath) {
      loadBatchJobs(workspacePath);
    }
  }, [workspacePath, checkBatchStatus, loadBatchJobs]);

  // Listen for batch events to refresh jobs
  useEffect(() => {
    let unlisten: UnlistenFn | null = null;
    listen<Record<string, unknown>>('sf_batch_event', (event) => {
      const data = event.payload;
      if (data.type === 'sf_job_update' || data.type === 'sf_job_created' || data.type === 'sf_batch_status') {
        if (workspacePath) {
          loadBatchJobs(workspacePath);
          loadSessions(workspacePath);
        }
      }
    }).then((fn) => { unlisten = fn; });
    return () => { if (unlisten) unlisten(); };
  }, [workspacePath, loadBatchJobs, loadSessions]);

  const handleStartBatch = async () => {
    if (!workspacePath) return;
    await startBatchAutomation(workspacePath);
  };

  const handleStopBatch = async () => {
    await stopBatchAutomation();
  };

  const isAnalyzing = status === 'analyzing';
  const isExporting = status === 'exporting';
  const isBusy = isAnalyzing || isExporting;

  // No workspace configured
  if (!workspacePath) {
    return (
      <div style={{
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        height: '100%', padding: '2rem',
      }}>
        <div style={{ textAlign: 'center', color: 'var(--text-muted)' }}>
          <div style={{ fontSize: '3rem', marginBottom: '1rem' }}>📱</div>
          <h2 style={{ color: 'var(--text-primary)', marginBottom: '0.5rem' }}>Shorts Factory</h2>
          <p style={{ marginBottom: '1rem' }}>
            Configure your workspace path in Settings first.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div style={{
      display: 'flex', height: '100%', gap: '1rem', padding: '1rem',
      overflow: 'hidden',
    }}>
      {/* Left Panel — Sessions */}
      <div style={{
        width: '320px', flexShrink: 0,
        display: 'flex', flexDirection: 'column', gap: '0.75rem',
        overflow: 'hidden',
      }}>
        <div style={{
          display: 'flex', justifyContent: 'space-between', alignItems: 'center',
        }}>
          <h3 style={{ fontSize: '1rem', fontWeight: 600 }}>Sessions</h3>
          <button
            onClick={handleAnalyze}
            disabled={isBusy}
            style={{
              padding: '6px 14px', borderRadius: '6px',
              background: isBusy ? 'var(--bg-tertiary)' : 'var(--accent-primary)',
              border: 'none', color: '#fff',
              fontSize: '0.8rem', fontWeight: 600,
              cursor: isBusy ? 'not-allowed' : 'pointer',
              opacity: isBusy ? 0.5 : 1,
            }}
          >
            + Analyze Session
          </button>
        </div>

        {/* Recording Panel — Hotkey Logger */}
        <div style={{
          background: hotkeyRunning ? 'rgba(239, 68, 68, 0.08)' : 'var(--bg-card)',
          border: hotkeyRunning ? '1px solid rgba(239, 68, 68, 0.4)' : '1px solid var(--border-color)',
          borderRadius: '8px', padding: '0.75rem',
        }}>
          {!hotkeyRunning ? (
            <>
              <div style={{ fontSize: '0.8rem', fontWeight: 600, marginBottom: '0.5rem', color: 'var(--text-primary)' }}>
                Start Recording Session
              </div>
              <input
                type="text"
                placeholder="Session name (e.g. shorts_feb12)"
                value={sessionName}
                onChange={(e) => setSessionName(e.target.value)}
                style={{
                  width: '100%', padding: '6px 10px', marginBottom: '0.5rem',
                  background: 'var(--bg-tertiary)', border: '1px solid var(--border-color)',
                  borderRadius: '6px', color: 'var(--text-primary)', fontSize: '0.8rem',
                }}
              />
              <button
                onClick={handleStartHotkeys}
                disabled={!sessionName.trim()}
                style={{
                  width: '100%', padding: '8px', borderRadius: '6px',
                  background: sessionName.trim() ? '#ef4444' : 'var(--bg-tertiary)',
                  border: 'none', color: '#fff', fontSize: '0.8rem', fontWeight: 600,
                  cursor: sessionName.trim() ? 'pointer' : 'not-allowed',
                  opacity: sessionName.trim() ? 1 : 0.5,
                }}
              >
                Start Hotkey Logger
              </button>
              <div style={{ fontSize: '0.65rem', color: 'var(--text-muted)', marginTop: '0.4rem' }}>
                1 = Start &middot; 2 = End &middot; r = Set recording start &middot; s = Stop
              </div>
            </>
          ) : (
            <>
              <div style={{
                display: 'flex', alignItems: 'center', gap: '0.5rem',
                marginBottom: '0.5rem',
              }}>
                <span style={{
                  width: '8px', height: '8px', borderRadius: '50%',
                  background: '#ef4444', animation: 'pulse 1.5s infinite',
                }} />
                <span style={{ fontSize: '0.8rem', fontWeight: 600, color: '#ef4444' }}>
                  Recording — {sessionName}
                </span>
              </div>
              <div style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', marginBottom: '0.5rem' }}>
                <b>1</b> = Start &middot; <b>2</b> = End &middot; <b>r</b> = Recording start &middot; <b>s</b> = Stop
              </div>
              {markerFilePath && (
                <div style={{
                  fontSize: '0.65rem', color: 'var(--text-muted)',
                  marginBottom: '0.5rem', wordBreak: 'break-all',
                }}>
                  Markers: {markerFilePath.split(/[/\\]/).pop()}
                </div>
              )}
              <button
                onClick={handleStopHotkeys}
                style={{
                  width: '100%', padding: '8px', borderRadius: '6px',
                  background: 'var(--bg-tertiary)', border: '1px solid rgba(239, 68, 68, 0.4)',
                  color: '#ef4444', fontSize: '0.8rem', fontWeight: 600,
                  cursor: 'pointer',
                }}
              >
                Stop Hotkey Logger
              </button>
            </>
          )}
        </div>

        {/* Progress bar during analysis */}
        {isAnalyzing && (
          <div style={{
            background: 'var(--bg-card)', border: '1px solid var(--border-color)',
            borderRadius: '8px', padding: '0.75rem',
          }}>
            <div style={{
              fontSize: '0.75rem', color: 'var(--text-secondary)',
              marginBottom: '0.4rem',
            }}>
              {progress.stage}
            </div>
            <div style={{
              height: '6px', background: 'var(--bg-tertiary)',
              borderRadius: '3px', overflow: 'hidden',
            }}>
              <div style={{
                height: '100%', width: `${progress.percent}%`,
                background: 'var(--accent-primary)',
                borderRadius: '3px',
                transition: 'width 0.3s ease',
              }} />
            </div>
          </div>
        )}

        {/* Session list */}
        <div style={{ flex: 1, overflowY: 'auto' }}>
          <SessionList
            sessions={sessions}
            selectedId={selectedSessionId}
            onSelect={handleSelectSession}
            onDelete={handleDeleteSession}
          />
        </div>

        {/* Batch Automation Panel */}
        <div style={{
          background: batchRunning ? 'rgba(34, 197, 94, 0.08)' : 'var(--bg-card)',
          border: batchRunning ? '1px solid rgba(34, 197, 94, 0.4)' : '1px solid var(--border-color)',
          borderRadius: '8px', padding: '0.75rem',
        }}>
          <div style={{
            display: 'flex', justifyContent: 'space-between', alignItems: 'center',
            marginBottom: '0.4rem',
          }}>
            <div style={{ fontSize: '0.8rem', fontWeight: 600, color: 'var(--text-primary)' }}>
              Auto Export
            </div>
            {batchRunning ? (
              <button
                onClick={handleStopBatch}
                style={{
                  padding: '4px 12px', borderRadius: '6px',
                  background: 'var(--bg-tertiary)', border: '1px solid rgba(239, 68, 68, 0.4)',
                  color: '#ef4444', fontSize: '0.7rem', fontWeight: 600,
                  cursor: 'pointer',
                }}
              >
                Stop
              </button>
            ) : (
              <button
                onClick={handleStartBatch}
                disabled={!workspacePath}
                style={{
                  padding: '4px 12px', borderRadius: '6px',
                  background: workspacePath ? '#22c55e' : 'var(--bg-tertiary)',
                  border: 'none', color: '#fff', fontSize: '0.7rem', fontWeight: 600,
                  cursor: workspacePath ? 'pointer' : 'not-allowed',
                  opacity: workspacePath ? 1 : 0.5,
                }}
              >
                Start
              </button>
            )}
          </div>
          {batchRunning && (
            <div style={{
              display: 'flex', alignItems: 'center', gap: '0.4rem',
              fontSize: '0.7rem', color: '#22c55e',
            }}>
              <span style={{
                width: '6px', height: '6px', borderRadius: '50%',
                background: '#22c55e', animation: 'pulse 1.5s infinite',
              }} />
              Watching inbox for new recordings...
            </div>
          )}
          {!batchRunning && (
            <div style={{ fontSize: '0.65rem', color: 'var(--text-muted)' }}>
              Drop video + markers in shorts_factory/inbox/
            </div>
          )}
          {batchJobs.length > 0 && (
            <div style={{ marginTop: '0.5rem' }}>
              {batchJobs.slice(0, 5).map((job) => (
                <div key={job.id} style={{
                  display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                  padding: '4px 0', borderTop: '1px solid var(--border-color)',
                  fontSize: '0.65rem',
                }}>
                  <span style={{ color: 'var(--text-secondary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: '160px' }}>
                    {job.input_file.split(/[/\\]/).pop()}
                  </span>
                  <span style={{
                    color: job.status === 'completed' ? '#22c55e'
                      : job.status === 'failed' ? '#ef4444'
                      : job.status === 'processing' || job.status === 'exporting' ? 'var(--accent-primary)'
                      : 'var(--text-muted)',
                    fontWeight: 600,
                  }}>
                    {job.status === 'completed' ? `✓ ${job.clips_exported} clips`
                      : job.status === 'failed' ? '✗ Failed'
                      : job.status === 'processing' || job.status === 'exporting'
                        ? `${Math.round(job.progress_percent)}%`
                      : 'Pending'}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Settings */}
        <FactorySettings
          micTrack={micTrack}
          desktopTrack={desktopTrack}
          micVolume={micVolume}
          desktopVolume={desktopVolume}
          onMicTrackChange={setMicTrack}
          onDesktopTrackChange={setDesktopTrack}
          onMicVolumeChange={setMicVolume}
          onDesktopVolumeChange={setDesktopVolume}
        />

        {/* Enhanced Editing */}
        <div style={{
          background: 'var(--bg-card)', border: '1px solid var(--border-color)',
          borderRadius: '8px', overflow: 'hidden',
        }}>
          <div style={{
            padding: '0.6rem 0.75rem',
            fontSize: '0.8rem', fontWeight: 600, color: 'var(--text-primary)',
            borderBottom: '1px solid var(--border-color)',
          }}>
            Enhanced Editing
          </div>
          <div style={{ padding: '0.6rem 0.75rem' }}>
            <EnhancedSettings />
          </div>
        </div>
      </div>

      {/* Right Panel — Clips */}
      <div style={{
        flex: 1, display: 'flex', flexDirection: 'column',
        overflow: 'hidden',
      }}>
        <div style={{
          display: 'flex', justifyContent: 'space-between', alignItems: 'center',
          marginBottom: '0.75rem',
        }}>
          <h3 style={{ fontSize: '1rem', fontWeight: 600 }}>
            {selectedSessionId ? 'Detected Clips' : 'Select a Session'}
          </h3>

          {selectedSessionId && clips.length > 0 && (
            <button
              onClick={handleExport}
              disabled={isBusy || selectedClipIds.size === 0}
              style={{
                padding: '8px 20px', borderRadius: '8px',
                background: (isBusy || selectedClipIds.size === 0)
                  ? 'var(--bg-tertiary)'
                  : 'var(--success)',
                border: 'none', color: '#fff',
                fontSize: '0.85rem', fontWeight: 600,
                cursor: (isBusy || selectedClipIds.size === 0) ? 'not-allowed' : 'pointer',
                opacity: (isBusy || selectedClipIds.size === 0) ? 0.5 : 1,
              }}
            >
              {isExporting
                ? `Exporting... ${progress.percent}%`
                : `Export ${selectedClipIds.size} Clip${selectedClipIds.size !== 1 ? 's' : ''}`}
            </button>
          )}
        </div>

        {/* Export progress */}
        {isExporting && (
          <div style={{
            background: 'var(--bg-card)', border: '1px solid var(--border-color)',
            borderRadius: '8px', padding: '0.75rem', marginBottom: '0.75rem',
          }}>
            <div style={{
              fontSize: '0.75rem', color: 'var(--text-secondary)',
              marginBottom: '0.4rem',
            }}>
              {progress.stage}
            </div>
            <div style={{
              height: '6px', background: 'var(--bg-tertiary)',
              borderRadius: '3px', overflow: 'hidden',
            }}>
              <div style={{
                height: '100%', width: `${progress.percent}%`,
                background: 'var(--success)',
                borderRadius: '3px',
                transition: 'width 0.3s ease',
              }} />
            </div>
          </div>
        )}

        {/* Error */}
        {error && (
          <div style={{
            background: 'rgba(244, 67, 54, 0.1)',
            border: '1px solid rgba(244, 67, 54, 0.3)',
            borderRadius: '8px', padding: '0.75rem',
            marginBottom: '0.75rem', fontSize: '0.8rem',
            color: '#f44336',
          }}>
            {error}
          </div>
        )}

        {/* Clip grid */}
        <div style={{ flex: 1, overflow: 'hidden' }}>
          {selectedSessionId ? (
            <ClipGrid
              clips={clips}
              selectedIds={selectedClipIds}
              onToggle={toggleClipSelection}
              onSelectAll={selectAllClips}
              onDeselectAll={deselectAllClips}
            />
          ) : (
            <div style={{
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              height: '100%', color: 'var(--text-muted)', fontSize: '0.9rem',
            }}>
              <div style={{ textAlign: 'center' }}>
                <div style={{ fontSize: '2.5rem', marginBottom: '0.75rem' }}>📱</div>
                <p>Select a session from the left to view detected clips</p>
                <p style={{ fontSize: '0.8rem', marginTop: '0.5rem', color: 'var(--text-muted)' }}>
                  Or click "+ Analyze Session" to process a new scrolling recording
                </p>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
