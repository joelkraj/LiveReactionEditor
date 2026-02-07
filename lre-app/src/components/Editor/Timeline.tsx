import { useEditorStore } from '../../stores/editorStore';

export function Timeline() {
  const { segments, webcamRegions, videoMeta, previewTimestamp, seekPreview } = useEditorStore();

  if (!videoMeta) return null;

  const duration = videoMeta.duration;

  const handleClick = (e: React.MouseEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const percent = x / rect.width;
    const newTime = percent * duration;
    seekPreview(newTime);
  };

  const timeToPercent = (time: number) => (time / duration) * 100;

  return (
    <div className="timeline-container">
      <div className="timeline-label">Timeline (Yellow=Webcam Region, Green=Webcam Seg, Blue=Desktop Seg)</div>
      <div className="timeline-bar regions-bar" onClick={handleClick} style={{ position: 'relative', overflow: 'hidden' }}>

        {/* Segments */}
        {segments.map((seg, index) => (
          <div
            key={index}
            className="timeline-segment"
            style={{
              position: 'absolute',
              left: `${timeToPercent(seg.start)}%`,
              width: `${timeToPercent(seg.end - seg.start)}%`,
              top: 0,
              height: '100%',
              background: seg.context === 'webcam' ? 'rgba(34, 197, 94, 0.4)' : 'rgba(59, 130, 246, 0.4)',
              zIndex: 0,
            }}
            title={`${seg.context}: ${seg.start.toFixed(1)}s - ${seg.end.toFixed(1)}s`}
          />
        ))}

        {/* Webcam Regions */}
        {webcamRegions.map((region, index) => (
          <div
            key={region.id}
            className={`timeline-segment region ${index % 2 === 0 ? 'even' : 'odd'}`}
            style={{
              left: `${timeToPercent(region.start_time)}%`,
              width: `${timeToPercent(region.end_time - region.start_time)}%`,
              zIndex: 1,
              background: 'rgba(255, 255, 0, 0.3)',
              border: '1px solid gold'
            }}
            title={`Region ${index + 1}: ${region.position}`}
          />
        ))}

        {/* Playhead */}
        <div
          className="timeline-playhead"
          style={{ left: `${timeToPercent(previewTimestamp)}%`, zIndex: 10 }}
        />
      </div>
    </div>
  );
}
