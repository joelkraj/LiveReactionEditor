import { useEditorStore } from '../../stores/editorStore';
import { Slider } from '../shared/Slider';
import { Dropdown } from '../shared/Dropdown';

export function EditSettings() {
  const { settings, updateSettings, videoPath } = useEditorStore();

  if (!videoPath) return null;

  const zoomSpeedOptions = [
    { value: 'smooth', label: 'Smooth' },
    { value: 'medium', label: 'Medium' },
    { value: 'snappy', label: 'Snappy' },
    { value: 'instant', label: 'Instant' },
  ];

  return (
    <div className="card" style={{ border: '1px solid #444', background: '#111' }}>
      <h2 className="card-title">Edit Settings</h2>

      <Slider
        label="Silence Threshold"
        value={Math.abs(settings.silence_threshold_db)}
        onChange={(val) => updateSettings({ silence_threshold_db: -val })}
        min={20}
        max={70}
        formatValue={(v) => `-${v}dB`}
        debounceMs={100}
      />

      <Slider
        label="Min Silence Duration"
        value={settings.min_silence_duration}
        onChange={(val) => updateSettings({ min_silence_duration: val })}
        min={1.0}
        max={10.0}
        step={0.5}
        formatValue={(v) => `${v.toFixed(1)}s`}
        debounceMs={100}
      />

      <Slider
        label="Max Zoom"
        value={settings.max_zoom}
        onChange={(val) => updateSettings({ max_zoom: val })}
        min={1.5}
        max={3.0}
        step={0.1}
        formatValue={(v) => `${v.toFixed(1)}x`}
        debounceMs={100}
      />

      <div className="settings-row">
        <Dropdown
          label="Zoom Speed"
          value={settings.zoom_speed}
          options={zoomSpeedOptions}
          onChange={(val) => updateSettings({ zoom_speed: val as 'smooth' | 'medium' | 'snappy' | 'instant' })}
        />
      </div>

      <div className="settings-row" style={{ marginTop: '12px', display: 'flex', alignItems: 'center', gap: '8px' }}>
        <label style={{ display: 'flex', alignItems: 'center', gap: '6px', cursor: 'pointer', fontSize: '13px' }}>
          <input
            type="checkbox"
            checked={settings.use_whisper}
            onChange={(e) => updateSettings({ use_whisper: e.target.checked })}
          />
          Whisper Speech Detection
        </label>
        <span style={{ fontSize: '11px', color: '#888' }}>
          (more accurate, slower)
        </span>
      </div>
    </div>
  );
}
