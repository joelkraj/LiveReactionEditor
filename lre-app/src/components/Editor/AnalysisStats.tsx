import { useEditorStore } from '../../stores/editorStore';

function formatDuration(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  return `${mins}:${secs.toString().padStart(2, '0')}`;
}

export function AnalysisStats() {
  const { analysisStatus, stats } = useEditorStore();

  if (analysisStatus !== 'complete' || !stats) return null;

  return (
    <div className="card analysis-stats">
      <h2 className="card-title">Analysis Complete ✓</h2>
      <ul className="stats-list">
        <li>
          <strong>Silence removed:</strong> {formatDuration(stats.silence_removed)} ({stats.silence_pct}%)
        </li>
        <li>
          <strong>Output duration:</strong> {formatDuration(stats.output_duration)}
        </li>
        <li>
          <strong>Segments:</strong> {stats.segment_count}
        </li>
        <li>
          <strong>Zoom windows:</strong> {stats.zoom_window_count}
        </li>
        {stats.max_zoom_used > 1.0 && (
          <li>
            <strong>Max zoom used:</strong> {stats.max_zoom_used.toFixed(1)}x
          </li>
        )}
      </ul>
    </div>
  );
}
