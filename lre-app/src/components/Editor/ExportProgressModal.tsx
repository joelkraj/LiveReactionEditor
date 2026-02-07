import { useEditorStore } from '../../stores/editorStore';
import { Modal } from '../shared/Modal';
import { ProgressBar } from '../shared/ProgressBar';

function formatDuration(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  return `${mins}:${secs.toString().padStart(2, '0')}`;
}

export function ExportProgressModal() {
  const { 
    exportStatus, 
    exportProgress, 
    outputPath, 
    cancelExport,
    stats
  } = useEditorStore();

  const isOpen = exportStatus === 'exporting' || exportStatus === 'complete';

  const handleClose = () => {
    if (exportStatus === 'complete') {
      useEditorStore.setState({ exportStatus: 'idle' });
    }
  };

  const handleShowInFolder = async () => {
    if (outputPath) {
      try {
        const { invoke } = await import('@tauri-apps/api/core');
        await invoke('show_in_folder', { path: outputPath });
      } catch (e) {
        console.error('Failed to show in folder:', e);
      }
    }
    handleClose();
  };

  if (!isOpen) return null;

  return (
    <Modal 
      isOpen={isOpen} 
      onClose={handleClose} 
      title={exportStatus === 'complete' ? 'Export Complete! ✓' : 'Exporting Video'}
      showCloseButton={exportStatus === 'complete'}
    >
      <div className="export-modal">
        {exportStatus === 'exporting' && (
          <>
            <p className="export-stage">{exportProgress.stage}</p>
            
            <ProgressBar
              percent={exportProgress.percent}
              size="lg"
              color="blue"
            />

            {exportProgress.eta > 0 && (
              <p className="export-eta">
                Remaining: ~{formatDuration(exportProgress.eta)}
              </p>
            )}

            <p className="export-output">Output: {outputPath}</p>

            <div className="export-actions">
              <button className="btn btn-secondary" onClick={cancelExport}>
                Cancel
              </button>
            </div>
          </>
        )}

        {exportStatus === 'complete' && (
          <>
            <div className="export-stats">
              <p><strong>Output:</strong> {outputPath}</p>
              {stats && (
                <>
                  <p>
                    <strong>Duration:</strong> {formatDuration(stats.output_duration)} 
                    {' '}(saved {formatDuration(stats.silence_removed)})
                  </p>
                  <p><strong>Segments:</strong> {stats.segment_count}</p>
                </>
              )}
            </div>

            <div className="export-actions">
              <button className="btn btn-secondary" onClick={handleShowInFolder}>
                Show in Folder
              </button>
              <button className="btn btn-primary" onClick={handleClose}>
                Done
              </button>
            </div>
          </>
        )}
      </div>
    </Modal>
  );
}
