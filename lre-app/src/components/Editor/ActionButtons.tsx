import { useEditorStore } from '../../stores/editorStore';
import { save } from '@tauri-apps/plugin-dialog';

export function ActionButtons() {
  const {
    videoPath,
    regionsConfirmed,
    webcamRegions,
    micTrack,
    desktopTrack,
    analysisStatus,
    segments,
    analyze,
    startExport,
  } = useEditorStore();

  const hasRegions = webcamRegions.length > 0 && regionsConfirmed;
  const canAnalyze = hasRegions && micTrack !== null && desktopTrack !== null;
  const canExport = analysisStatus === 'complete' && segments.length > 0;

  const handleAnalyze = async () => {
    await analyze();
  };

  const handlePreview = () => {
    useEditorStore.getState().seekPreview(0);
  };

  const handleExport = async () => {
    if (!videoPath) return;

    try {
      const outputPath = await save({
        filters: [{ name: 'Video', extensions: ['mp4'] }],
        defaultPath: videoPath.replace(/\.[^/.]+$/, '_edited.mp4'),
      });

      if (outputPath) {
        await startExport(outputPath);
      }
    } catch (e) {
      console.error('Export error:', e);
    }
  };

  return (
    <div className="action-buttons">
      <button
        className={`btn ${canAnalyze ? 'btn-secondary' : 'btn-disabled'}`}
        onClick={handleAnalyze}
        disabled={!canAnalyze || analysisStatus === 'analyzing'}
        title={!canAnalyze ? "Please confirm regions and select audio tracks first" : "Start analysis"}
      >
        {analysisStatus === 'analyzing' ? 'Analyzing...' : 'Analyze'}
      </button>

      <button
        className={`btn ${canExport ? 'btn-secondary' : 'btn-disabled'}`}
        onClick={handlePreview}
        disabled={!canExport}
      >
        Preview
      </button>

      <button
        className={`btn ${canExport ? 'btn-primary' : 'btn-disabled'}`}
        onClick={handleExport}
        disabled={!canExport}
      >
        Export
      </button>
    </div>
  );
}
