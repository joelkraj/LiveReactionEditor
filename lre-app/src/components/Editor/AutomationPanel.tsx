import { useEffect, useState } from 'react';
import { useBatchStore, BatchJob } from '../../stores/batchStore';
import { getSetting } from '../../lib/store';
import { invoke } from '@tauri-apps/api/core';
import { UnlistenFn } from '@tauri-apps/api/event';

function formatFileName(path: string): string {
  const parts = path.replace(/\\/g, '/').split('/');
  return parts[parts.length - 1] || path;
}

function StatusBadge({ status }: { status: BatchJob['status'] }) {
  const colors: Record<string, { bg: string; text: string }> = {
    pending: { bg: 'rgba(255, 193, 7, 0.15)', text: '#ffc107' },
    processing: { bg: 'rgba(33, 150, 243, 0.15)', text: '#2196f3' },
    completed: { bg: 'rgba(76, 175, 80, 0.15)', text: '#4caf50' },
    failed: { bg: 'rgba(244, 67, 54, 0.15)', text: '#f44336' },
  };
  const c = colors[status] || colors.pending;
  return (
    <span
      style={{
        padding: '2px 8px',
        borderRadius: '4px',
        fontSize: '0.75rem',
        fontWeight: 600,
        backgroundColor: c.bg,
        color: c.text,
      }}
    >
      {status}
    </span>
  );
}

export function AutomationPanel() {
  const {
    isWatching,
    isPaused,
    jobs,
    workspacePath,
    startWatching,
    stopWatching,
    refreshJobs,
    deleteJob,
    setWorkspacePath,
    initListener,
  } = useBatchStore();

  const [webcamRegions, setWebcamRegions] = useState<any[]>([]);
  const [collapsed, setCollapsed] = useState(false);
  const [showSettings, setShowSettings] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [settingsSaved, setSettingsSaved] = useState(false);

  const [batchSettings, setBatchSettings] = useState({
    silence_threshold_db: -40.0,
    min_silence_duration: 1.5,
    max_zoom: 2.5,
    zoom_speed: 'instant',
    use_whisper: false,
    whisper_model_size: 'base',
  });
  const [micTrack, setMicTrack] = useState(0);
  const [desktopTrack, setDesktopTrack] = useState(1);

  // Load workspace path, webcam regions, and init event listener on mount
  useEffect(() => {
    let unlisten: UnlistenFn | null = null;

    async function init() {
      const wsPath = await getSetting<string>('workspacePath', '');
      if (wsPath) {
        setWorkspacePath(wsPath);
        await refreshJobs();

        // Load batch config (webcam regions + analysis settings)
        try {
          const config = await invoke<any>('batch_get_config', { workspacePath: wsPath });
          setWebcamRegions(config.webcam_regions || []);
          if (config.analysis_config) {
            setBatchSettings((prev) => ({ ...prev, ...config.analysis_config }));
          }
          if (config.mic_track !== undefined) setMicTrack(config.mic_track);
          if (config.desktop_track !== undefined) setDesktopTrack(config.desktop_track);
        } catch (err) {
          console.error('Failed to load batch config:', err);
        }
      }
      unlisten = await initListener();
    }

    init();
    return () => {
      if (unlisten) unlisten();
    };
  }, []);

  const updateBatchSetting = (key: string, value: any) => {
    setBatchSettings((prev) => {
      const updated = { ...prev, [key]: value };
      // Auto-save to batch_config.json
      if (workspacePath) {
        invoke('batch_set_analysis_config', {
          workspacePath,
          config: updated,
        }).then(() => {
          setSettingsSaved(true);
          setTimeout(() => setSettingsSaved(false), 1500);
        }).catch((err) => console.error('Failed to save batch settings:', err));
      }
      return updated;
    });
  };

  const updateTrackSetting = (key: 'mic_track' | 'desktop_track', value: number) => {
    const newMic = key === 'mic_track' ? value : micTrack;
    const newDesktop = key === 'desktop_track' ? value : desktopTrack;
    if (key === 'mic_track') setMicTrack(value);
    else setDesktopTrack(value);
    if (workspacePath) {
      invoke('batch_set_track_config', {
        workspacePath,
        micTrack: newMic,
        desktopTrack: newDesktop,
      }).then(() => {
        setSettingsSaved(true);
        setTimeout(() => setSettingsSaved(false), 1500);
      }).catch((err) => console.error('Failed to save track setting:', err));
    }
  };

  const handleToggle = async () => {
    setError(null);
    try {
      if (isWatching) {
        await stopWatching();
      } else {
        await startWatching();
      }
    } catch (err: any) {
      setError(err?.toString() || 'Failed to toggle batch watching');
    }
  };

  const pendingCount = jobs.filter((j) => j.status === 'pending').length;
  const processingCount = jobs.filter((j) => j.status === 'processing').length;
  const completedCount = jobs.filter((j) => j.status === 'completed').length;
  const failedCount = jobs.filter((j) => j.status === 'failed').length;

  if (!workspacePath) {
    return (
      <div className="card" style={{ opacity: 0.7 }}>
        <h3 className="card-title" style={{ fontSize: '0.95rem' }}>
          Batch Automation
        </h3>
        <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem' }}>
          Configure a workspace in Settings to enable batch processing.
        </p>
      </div>
    );
  }

  return (
    <div className="card">
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          cursor: 'pointer',
        }}
        onClick={() => setCollapsed(!collapsed)}
      >
        <h3 className="card-title" style={{ fontSize: '0.95rem', margin: 0 }}>
          Batch Automation
          {isWatching && (
            <span
              style={{
                display: 'inline-block',
                width: 8,
                height: 8,
                borderRadius: '50%',
                backgroundColor: isPaused ? '#ffc107' : '#4caf50',
                marginLeft: 8,
              }}
            />
          )}
        </h3>
        <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
          {isWatching && (
            <span style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}>
              {pendingCount} pending · {processingCount} active · {completedCount} done
              {failedCount > 0 && ` · ${failedCount} failed`}
            </span>
          )}
          <button
            className={`btn ${isWatching ? 'btn-secondary' : 'btn-primary'}`}
            onClick={(e) => {
              e.stopPropagation();
              handleToggle();
            }}
            style={{ padding: '0.3rem 0.7rem', fontSize: '0.8rem' }}
          >
            {isWatching ? '⏹ Stop' : '▶ Start'}
          </button>
          <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
            {collapsed ? '▸' : '▾'}
          </span>
        </div>
      </div>

      {error && (
        <p style={{ color: '#f44336', fontSize: '0.8rem', marginTop: '0.5rem' }}>{error}</p>
      )}

      {!collapsed && (
        <div style={{ marginTop: '0.75rem' }}>
          {isWatching && (
            <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', marginBottom: '0.5rem' }}>
              Watching: <code style={{ fontSize: '0.75rem' }}>{workspacePath}/longform/inbox/</code>
            </p>
          )}

          {/* Batch Settings */}
          <div style={{ marginBottom: '0.75rem' }}>
            <div
              onClick={() => setShowSettings(!showSettings)}
              style={{ cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '0.4rem', marginBottom: '0.4rem' }}
            >
              <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                {showSettings ? '▾' : '▸'} Edit Settings
              </span>
              {settingsSaved && (
                <span style={{ fontSize: '0.7rem', color: '#4caf50' }}>Saved</span>
              )}
            </div>
            {showSettings && (
              <div style={{ padding: '0.5rem', borderRadius: 6, backgroundColor: 'rgba(255,255,255,0.03)', border: '1px solid #333' }}>
                <div className="slider-group">
                  <div className="slider-header">
                    <span className="slider-label" style={{ fontSize: '0.8rem' }}>Silence Threshold</span>
                    <span className="slider-value" style={{ fontSize: '0.8rem' }}>-{Math.abs(batchSettings.silence_threshold_db)}dB</span>
                  </div>
                  <input
                    type="range" className="slider" min={20} max={70} step={1}
                    value={Math.abs(batchSettings.silence_threshold_db)}
                    onChange={(e) => updateBatchSetting('silence_threshold_db', -Number(e.target.value))}
                  />
                </div>
                <div className="slider-group">
                  <div className="slider-header">
                    <span className="slider-label" style={{ fontSize: '0.8rem' }}>Min Silence Duration</span>
                    <span className="slider-value" style={{ fontSize: '0.8rem' }}>{batchSettings.min_silence_duration.toFixed(1)}s</span>
                  </div>
                  <input
                    type="range" className="slider" min={1} max={10} step={0.5}
                    value={batchSettings.min_silence_duration}
                    onChange={(e) => updateBatchSetting('min_silence_duration', Number(e.target.value))}
                  />
                </div>
                <div className="slider-group">
                  <div className="slider-header">
                    <span className="slider-label" style={{ fontSize: '0.8rem' }}>Max Zoom</span>
                    <span className="slider-value" style={{ fontSize: '0.8rem' }}>{batchSettings.max_zoom.toFixed(1)}x</span>
                  </div>
                  <input
                    type="range" className="slider" min={1.5} max={3.0} step={0.1}
                    value={batchSettings.max_zoom}
                    onChange={(e) => updateBatchSetting('max_zoom', Number(e.target.value))}
                  />
                </div>
                <div style={{ marginTop: '0.4rem' }}>
                  <label style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', marginRight: '0.5rem' }}>Zoom Speed</label>
                  <select
                    className="input-field select-field"
                    value={batchSettings.zoom_speed}
                    onChange={(e) => updateBatchSetting('zoom_speed', e.target.value)}
                    style={{ fontSize: '0.8rem', padding: '0.25rem 0.5rem' }}
                  >
                    <option value="smooth">Smooth</option>
                    <option value="medium">Medium</option>
                    <option value="snappy">Snappy</option>
                    <option value="instant">Instant</option>
                  </select>
                </div>

                <div className="divider" style={{ margin: '0.5rem 0' }} />

                <div style={{ display: 'flex', gap: '1rem', alignItems: 'center', marginBottom: '0.4rem' }}>
                  <div>
                    <label style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', display: 'block', marginBottom: '0.2rem' }}>Mic Track</label>
                    <input
                      type="number" min={0} max={10}
                      className="input-field"
                      value={micTrack}
                      onChange={(e) => updateTrackSetting('mic_track', Number(e.target.value))}
                      style={{ width: 60, fontSize: '0.8rem', padding: '0.25rem 0.5rem' }}
                    />
                  </div>
                  <div>
                    <label style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', display: 'block', marginBottom: '0.2rem' }}>Desktop Track</label>
                    <input
                      type="number" min={-1} max={10}
                      className="input-field"
                      value={desktopTrack}
                      onChange={(e) => updateTrackSetting('desktop_track', Number(e.target.value))}
                      style={{ width: 60, fontSize: '0.8rem', padding: '0.25rem 0.5rem' }}
                    />
                    <span style={{ fontSize: '0.7rem', color: 'var(--text-secondary)' }}> (-1 = none)</span>
                  </div>
                </div>

                <div style={{ marginTop: '0.4rem', display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '6px', cursor: 'pointer', fontSize: '0.8rem' }}>
                    <input
                      type="checkbox"
                      checked={batchSettings.use_whisper || false}
                      onChange={(e) => updateBatchSetting('use_whisper', e.target.checked)}
                    />
                    Whisper Speech Detection
                  </label>
                  <span style={{ fontSize: '0.7rem', color: '#888' }}>(more accurate, slower)</span>
                </div>
              </div>
            )}
          </div>

          {/* Webcam Regions Status */}
          <div style={{ marginBottom: '0.5rem' }}>
            <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', marginBottom: '0.25rem' }}>
              Webcam Regions: {webcamRegions.length > 0 ? (
                <span style={{ color: '#4caf50' }}>
                  {webcamRegions.length} region{webcamRegions.length > 1 ? 's' : ''} configured
                </span>
              ) : (
                <span style={{ color: '#ffc107' }}>
                  Not configured (videos will export without webcam zoom)
                </span>
              )}
            </p>
            {webcamRegions.length === 0 && (
              <p style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', fontStyle: 'italic' }}>
                Load a video, draw webcam regions, confirm, then click "Save for Batch".
              </p>
            )}
          </div>

          {jobs.length === 0 ? (
            <p style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', fontStyle: 'italic' }}>
              {isWatching
                ? 'No jobs yet. Drop video files in the inbox folder.'
                : 'Start watching to begin batch processing.'}
            </p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.4rem', maxHeight: 300, overflowY: 'auto' }}>
              {jobs.map((job) => (
                <div
                  key={job.id}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: '0.5rem',
                    padding: '0.4rem 0.5rem',
                    borderRadius: 6,
                    backgroundColor: 'rgba(255,255,255,0.03)',
                    fontSize: '0.8rem',
                  }}
                >
                  <span
                    style={{
                      flex: 1,
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                      whiteSpace: 'nowrap',
                    }}
                    title={job.input_file}
                  >
                    {formatFileName(job.input_file)}
                  </span>

                  {job.status === 'processing' && (
                    <div style={{ flex: '0 0 120px' }}>
                      <div
                        style={{
                          height: 6,
                          borderRadius: 3,
                          backgroundColor: 'rgba(33, 150, 243, 0.2)',
                          overflow: 'hidden',
                        }}
                      >
                        <div
                          style={{
                            height: '100%',
                            width: `${job.progress_percent}%`,
                            backgroundColor: '#2196f3',
                            borderRadius: 3,
                            transition: 'width 0.3s ease',
                          }}
                        />
                      </div>
                      <span style={{ fontSize: '0.7rem', color: 'var(--text-secondary)' }}>
                        {Math.round(job.progress_percent)}% — {job.progress_stage}
                      </span>
                    </div>
                  )}

                  <StatusBadge status={job.status} />

                  {(job.status === 'completed' || job.status === 'failed') && (
                    <button
                      onClick={() => deleteJob(job.id)}
                      style={{
                        background: 'none',
                        border: 'none',
                        color: 'var(--text-secondary)',
                        cursor: 'pointer',
                        fontSize: '0.8rem',
                        padding: '0 4px',
                      }}
                      title="Remove from list"
                    >
                      ✕
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}

          {jobs.length > 0 && (
            <button
              onClick={() => refreshJobs()}
              style={{
                marginTop: '0.5rem',
                background: 'none',
                border: 'none',
                color: 'var(--text-secondary)',
                cursor: 'pointer',
                fontSize: '0.75rem',
                textDecoration: 'underline',
              }}
            >
              Refresh
            </button>
          )}
        </div>
      )}
    </div>
  );
}
