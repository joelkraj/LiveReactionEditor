import { useShortsFactoryStore } from '../../stores/shortsFactoryStore';

export function EnhancedSettings() {
  const { enhancedSettings, updateEnhancedSettings } = useShortsFactoryStore();
  const s = enhancedSettings;

  const labelStyle: React.CSSProperties = {
    fontSize: '0.75rem', color: 'var(--text-secondary)',
    marginBottom: '0.25rem', display: 'block',
  };

  const checkboxRow: React.CSSProperties = {
    display: 'flex', alignItems: 'center', gap: '0.5rem',
    padding: '0.4rem 0',
  };

  const selectStyle: React.CSSProperties = {
    padding: '4px 8px',
    background: 'var(--bg-tertiary)', border: '1px solid var(--border-color)',
    borderRadius: '6px', color: 'var(--text-primary)',
    fontSize: '0.8rem',
  };

  const inputStyle: React.CSSProperties = {
    width: '80px', padding: '4px 8px',
    background: 'var(--bg-tertiary)', border: '1px solid var(--border-color)',
    borderRadius: '6px', color: 'var(--text-primary)',
    fontSize: '0.8rem', textAlign: 'center',
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
      {/* Dynamic Captions Toggle */}
      <div style={checkboxRow}>
        <input
          type="checkbox"
          id="sf-captions"
          checked={s.enableCaptions}
          onChange={(e) => updateEnhancedSettings({ enableCaptions: e.target.checked })}
          style={{ accentColor: 'var(--accent-primary)' }}
        />
        <label htmlFor="sf-captions" style={{ fontSize: '0.8rem', color: 'var(--text-primary)', cursor: 'pointer' }}>
          Stanimus Captions (Whisper)
        </label>
      </div>

      {/* Face Zoom Toggle */}
      <div style={checkboxRow}>
        <input
          type="checkbox"
          id="sf-face-zoom"
          checked={s.enableFaceZoom}
          onChange={(e) => updateEnhancedSettings({ enableFaceZoom: e.target.checked })}
          style={{ accentColor: 'var(--accent-primary)' }}
        />
        <label htmlFor="sf-face-zoom" style={{ fontSize: '0.8rem', color: 'var(--text-primary)', cursor: 'pointer' }}>
          Face Zoom on Speech (1.2x)
        </label>
      </div>

      {/* Dynamic Player Detection Toggle */}
      <div style={checkboxRow}>
        <input
          type="checkbox"
          id="sf-auto-detect"
          checked={s.autoDetectPlayer}
          onChange={(e) => updateEnhancedSettings({ autoDetectPlayer: e.target.checked })}
          style={{ accentColor: 'var(--accent-primary)' }}
        />
        <label htmlFor="sf-auto-detect" style={{ fontSize: '0.8rem', color: 'var(--text-primary)', cursor: 'pointer' }}>
          Auto-Detect Player Size (Experimental)
        </label>
      </div>

      {/* Caption settings — only shown when captions enabled */}
      {s.enableCaptions && (
        <div style={{
          padding: '0.5rem 0.6rem', background: 'var(--bg-tertiary)',
          borderRadius: '6px', display: 'flex', flexDirection: 'column', gap: '0.5rem',
        }}>
          <span style={{ fontSize: '0.7rem', color: 'var(--text-muted)', fontWeight: 600, textTransform: 'uppercase' }}>
            Caption Settings
          </span>

          <div style={{ display: 'flex', gap: '0.75rem', alignItems: 'center' }}>
            <div>
              <label style={labelStyle}>Font Size</label>
              <input
                type="number" min={32} max={120} step={4}
                value={s.captionFontSize}
                onChange={(e) => updateEnhancedSettings({ captionFontSize: parseInt(e.target.value) || 64 })}
                style={inputStyle}
              />
            </div>
            <div>
              <label style={labelStyle}>Whisper Model</label>
              <select
                value={s.whisperModelSize}
                onChange={(e) => updateEnhancedSettings({ whisperModelSize: e.target.value })}
                style={selectStyle}
              >
                <option value="tiny">Tiny (fastest)</option>
                <option value="base">Base (default)</option>
                <option value="small">Small (better)</option>
                <option value="medium">Medium (best)</option>
              </select>
            </div>
          </div>

          <div>
            <label style={labelStyle}>Font</label>
            <select
              value={s.captionFontName}
              onChange={(e) => updateEnhancedSettings({ captionFontName: e.target.value })}
              style={{ ...selectStyle, width: '100%' }}
            >
              <option value="Komika Axis">Komika Axis</option>
              <option value="Arial Black">Arial Black</option>
              <option value="Impact">Impact</option>
              <option value="Montserrat Black">Montserrat Black</option>
              <option value="Bebas Neue">Bebas Neue</option>
            </select>
          </div>
        </div>
      )}
    </div>
  );
}
