import { SFClip } from '../../stores/shortsFactoryStore';

function formatTime(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  return `${mins}:${secs.toString().padStart(2, '0')}`;
}

function ScoreBadge({ score }: { score: number }) {
  const pct = Math.round(score * 100);
  let color = '#f44336';
  if (pct >= 70) color = '#4caf50';
  else if (pct >= 50) color = '#ffc107';
  else if (pct >= 30) color = '#ff9800';

  return (
    <span style={{
      padding: '2px 6px', borderRadius: '4px',
      fontSize: '0.7rem', fontWeight: 700,
      backgroundColor: `${color}22`, color,
    }}>
      {pct}%
    </span>
  );
}

function MarkerBadge({ type }: { type: string }) {
  const isMarked = type === 'marked';
  return (
    <span style={{
      padding: '2px 6px', borderRadius: '4px',
      fontSize: '0.65rem', fontWeight: 600,
      backgroundColor: isMarked ? 'rgba(124, 58, 237, 0.15)' : 'rgba(158, 158, 158, 0.15)',
      color: isMarked ? '#a78bfa' : '#9e9e9e',
    }}>
      {isMarked ? 'F1/F2' : 'AUTO'}
    </span>
  );
}

function ExportBadge({ status }: { status: string }) {
  if (status !== 'exported') return null;
  return (
    <span style={{
      padding: '2px 6px', borderRadius: '4px',
      fontSize: '0.65rem', fontWeight: 600,
      backgroundColor: 'rgba(76, 175, 80, 0.15)',
      color: '#4caf50',
    }}>
      EXPORTED
    </span>
  );
}

interface ClipGridProps {
  clips: SFClip[];
  selectedIds: Set<string>;
  onToggle: (id: string) => void;
  onSelectAll: () => void;
  onDeselectAll: () => void;
}

export function ClipGrid({ clips, selectedIds, onToggle, onSelectAll, onDeselectAll }: ClipGridProps) {
  if (clips.length === 0) {
    return (
      <div style={{
        padding: '2rem', textAlign: 'center',
        color: 'var(--text-muted)', fontSize: '0.85rem',
      }}>
        No clips detected. Select a session to view its clips.
      </div>
    );
  }

  const allSelected = clips.length > 0 && clips.every(c => selectedIds.has(c.id));

  return (
    <div>
      {/* Toolbar */}
      <div style={{
        display: 'flex', justifyContent: 'space-between', alignItems: 'center',
        marginBottom: '0.75rem', padding: '0.5rem 0',
      }}>
        <span style={{ fontSize: '0.85rem', color: 'var(--text-secondary)' }}>
          {clips.length} clips &middot; {selectedIds.size} selected
        </span>
        <div style={{ display: 'flex', gap: '0.5rem' }}>
          <button
            onClick={allSelected ? onDeselectAll : onSelectAll}
            style={{
              padding: '4px 12px', borderRadius: '6px',
              background: 'var(--bg-tertiary)', border: '1px solid var(--border-color)',
              color: 'var(--text-primary)', fontSize: '0.75rem',
              cursor: 'pointer',
            }}
          >
            {allSelected ? 'Deselect All' : 'Select All'}
          </button>
        </div>
      </div>

      {/* Clip List */}
      <div style={{
        display: 'flex', flexDirection: 'column', gap: '0.5rem',
        maxHeight: 'calc(100vh - 340px)', overflowY: 'auto',
      }}>
        {clips.map((clip) => {
          const isSelected = selectedIds.has(clip.id);
          return (
            <div
              key={clip.id}
              onClick={() => onToggle(clip.id)}
              style={{
                display: 'flex', alignItems: 'center', gap: '0.75rem',
                padding: '0.6rem 0.75rem',
                background: isSelected ? 'rgba(124, 58, 237, 0.08)' : 'var(--bg-card)',
                border: isSelected
                  ? '1px solid var(--accent-primary)'
                  : '1px solid var(--border-color)',
                borderRadius: '8px',
                cursor: 'pointer',
                transition: 'all var(--transition-fast)',
              }}
            >
              {/* Checkbox */}
              <div style={{
                width: '18px', height: '18px', borderRadius: '4px',
                border: isSelected ? '2px solid var(--accent-primary)' : '2px solid var(--border-color)',
                background: isSelected ? 'var(--accent-primary)' : 'transparent',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                flexShrink: 0,
              }}>
                {isSelected && (
                  <span style={{ color: '#fff', fontSize: '0.7rem', fontWeight: 700 }}>✓</span>
                )}
              </div>

              {/* Clip info */}
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{
                  display: 'flex', alignItems: 'center', gap: '0.5rem',
                  marginBottom: '0.2rem',
                }}>
                  <span style={{ fontSize: '0.8rem', fontWeight: 600, color: 'var(--text-primary)' }}>
                    {formatTime(clip.clip_start)} — {formatTime(clip.clip_end)}
                  </span>
                  <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                    ({clip.duration.toFixed(1)}s)
                  </span>
                </div>
                <div style={{ display: 'flex', gap: '0.4rem', alignItems: 'center' }}>
                  <ScoreBadge score={clip.score} />
                  <MarkerBadge type={clip.marker_type} />
                  <ExportBadge status={clip.status} />
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
