import { useState } from 'react';

interface FactorySettingsProps {
  micTrack: number;
  desktopTrack: number;
  micVolume: number;
  desktopVolume: number;
  onMicTrackChange: (v: number) => void;
  onDesktopTrackChange: (v: number) => void;
  onMicVolumeChange: (v: number) => void;
  onDesktopVolumeChange: (v: number) => void;
}

export function FactorySettings({
  micTrack, desktopTrack,
  micVolume, desktopVolume,
  onMicTrackChange, onDesktopTrackChange,
  onMicVolumeChange, onDesktopVolumeChange,
}: FactorySettingsProps) {
  const [isExpanded, setIsExpanded] = useState(false);

  const labelStyle: React.CSSProperties = {
    fontSize: '0.75rem', color: 'var(--text-secondary)',
    marginBottom: '0.25rem', display: 'block',
  };

  const inputStyle: React.CSSProperties = {
    width: '60px', padding: '4px 8px',
    background: 'var(--bg-tertiary)', border: '1px solid var(--border-color)',
    borderRadius: '6px', color: 'var(--text-primary)',
    fontSize: '0.8rem', textAlign: 'center',
  };

  const sliderStyle: React.CSSProperties = {
    width: '100%', accentColor: 'var(--accent-primary)',
  };

  return (
    <div style={{
      background: 'var(--bg-card)', border: '1px solid var(--border-color)',
      borderRadius: '8px', overflow: 'hidden',
    }}>
      <button
        onClick={() => setIsExpanded(!isExpanded)}
        style={{
          width: '100%', padding: '0.6rem 0.75rem',
          background: 'transparent', border: 'none',
          color: 'var(--text-primary)', fontSize: '0.8rem',
          fontWeight: 600, cursor: 'pointer',
          display: 'flex', justifyContent: 'space-between', alignItems: 'center',
        }}
      >
        <span>Settings</span>
        <span style={{ fontSize: '0.7rem', color: 'var(--text-muted)' }}>
          {isExpanded ? '▲' : '▼'}
        </span>
      </button>

      {isExpanded && (
        <div style={{ padding: '0 0.75rem 0.75rem', display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
          {/* Track indices */}
          <div style={{ display: 'flex', gap: '1rem' }}>
            <div>
              <label style={labelStyle}>Mic Track</label>
              <input
                type="number" min={0} max={10}
                value={micTrack}
                onChange={(e) => onMicTrackChange(parseInt(e.target.value) || 0)}
                style={inputStyle}
              />
            </div>
            <div>
              <label style={labelStyle}>Desktop Track</label>
              <input
                type="number" min={0} max={10}
                value={desktopTrack}
                onChange={(e) => onDesktopTrackChange(parseInt(e.target.value) || 1)}
                style={inputStyle}
              />
            </div>
          </div>

          {/* Volume levels */}
          <div>
            <label style={labelStyle}>Mic Volume: {Math.round(micVolume * 100)}%</label>
            <input
              type="range" min={0} max={200} step={5}
              value={micVolume * 100}
              onChange={(e) => onMicVolumeChange(parseInt(e.target.value) / 100)}
              style={sliderStyle}
            />
          </div>
          <div>
            <label style={labelStyle}>Desktop Volume: {Math.round(desktopVolume * 100)}%</label>
            <input
              type="range" min={0} max={200} step={5}
              value={desktopVolume * 100}
              onChange={(e) => onDesktopVolumeChange(parseInt(e.target.value) / 100)}
              style={sliderStyle}
            />
          </div>
        </div>
      )}
    </div>
  );
}
