import { useEditorStore } from '../../stores/editorStore';
import { Dropdown } from '../shared/Dropdown';

export function TrackSelector() {
  const { 
    videoMeta, 
    micTrack, 
    desktopTrack, 
    setMicTrack, 
    setDesktopTrack 
  } = useEditorStore();

  if (!videoMeta || videoMeta.audio_tracks.length === 0) return null;

  const trackOptions = videoMeta.audio_tracks.map((track) => ({
    value: track.index,
    label: track.name || `Track ${track.index + 1} (${track.channels}ch)`,
  }));

  return (
    <div className="track-selector">
      <Dropdown
        label="Mic Track"
        value={micTrack}
        options={trackOptions}
        onChange={(val) => setMicTrack(val as number)}
        placeholder="Select mic track..."
      />
      <Dropdown
        label="Desktop Track"
        value={desktopTrack}
        options={trackOptions}
        onChange={(val) => setDesktopTrack(val as number)}
        placeholder="Select desktop track..."
      />
    </div>
  );
}
