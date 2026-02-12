import { useState } from 'react';
import { useEditorStore } from '../../stores/editorStore';
import { invoke } from '@tauri-apps/api/core';
import { getSetting } from '../../lib/store';

function formatTime(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  return `${mins}:${secs.toString().padStart(2, '0')}`;
}

export function RegionManager() {
  const {
    webcamRegions,
    isDrawingRegion,
    regionsConfirmed,
    previewTimestamp,
    setDrawingMode,
    deleteRegion,
    confirmRegions,
  } = useEditorStore();

  const [saving, setSaving] = useState(false);
  const [saveStatus, setSaveStatus] = useState<string>('');

  const saveForBatch = async () => {
    if (webcamRegions.length === 0) return;
    setSaving(true);
    setSaveStatus('');
    try {
      const workspacePath = await getSetting<string>('workspacePath', '');
      if (!workspacePath) {
        setSaveStatus('Configure workspace in Settings first');
        return;
      }
      await invoke('batch_set_webcam_regions', {
        workspacePath,
        regions: webcamRegions,
      });
      setSaveStatus('Saved for batch processing');
    } catch (err: any) {
      setSaveStatus(`Error: ${err?.toString() || 'Failed to save'}`);
    } finally {
      setSaving(false);
      setTimeout(() => setSaveStatus(''), 3000);
    }
  };

  const currentRegion = webcamRegions.find(r =>
    r.start_time <= previewTimestamp && previewTimestamp <= r.end_time
  );

  // if (webcamRegions.length === 0) {
  //   return null;
  // }

  return (
    <div className="region-manager">
      <div className="region-manager-header">
        <h3>Webcam Regions</h3>
        <span className="region-count">
          {webcamRegions.length} region{webcamRegions.length !== 1 ? 's' : ''}
        </span>
      </div>

      <div className="region-list">
        {webcamRegions.map((region, index) => (
          <div
            key={region.id}
            className={`region-item ${region.id === currentRegion?.id ? 'active' : ''}`}
          >
            <div className="region-item-header">
              <span className="region-name">
                Region {index + 1}
                {region.auto_detected && (
                  <span className="region-badge auto">auto</span>
                )}
              </span>
              <button
                onClick={() => deleteRegion(region.id)}
                className="btn-delete"
                title="Delete region"
              >
                ✕
              </button>
            </div>

            <div className="region-time">
              {formatTime(region.start_time)} → {formatTime(region.end_time)}
            </div>

            <div className="region-details">
              {region.position} • {region.w}×{region.h}
            </div>
          </div>
        ))}
      </div>

      <div className="region-actions">
        {isDrawingRegion ? (
          <div className="drawing-mode-info">
            <p className="drawing-hint">
              Draw a rectangle on the preview to mark your webcam
            </p>
            <button
              onClick={() => setDrawingMode(false)}
              className="btn btn-secondary"
            >
              Cancel
            </button>
          </div>
        ) : (
          <button
            onClick={() => setDrawingMode(true)}
            className="btn btn-secondary btn-add-region"
          >
            <span className="btn-icon">+</span>
            Add Region at {formatTime(previewTimestamp)}
          </button>
        )}

        <p className="region-help">
          Scrub to where your webcam moves, then add a new region
        </p>
      </div>

      <div className="region-confirm">
        {regionsConfirmed ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
            <div className="confirmed-badge">
              <span className="check-icon">✓</span>
              <span>Regions confirmed</span>
            </div>
            <button
              onClick={saveForBatch}
              disabled={saving}
              className="btn btn-secondary"
              style={{ fontSize: '0.8rem' }}
            >
              {saving ? 'Saving...' : 'Save for Batch'}
            </button>
            {saveStatus && (
              <span style={{ fontSize: '0.75rem', color: saveStatus.startsWith('Error') ? '#f44336' : '#4caf50' }}>
                {saveStatus}
              </span>
            )}
          </div>
        ) : (
          <button
            onClick={confirmRegions}
            className="btn btn-primary btn-confirm"
          >
            ✓ Confirm Regions
          </button>
        )}
      </div>
    </div>
  );
}
