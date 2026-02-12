import { SFSession } from '../../stores/shortsFactoryStore';

function formatDuration(seconds: number): string {
  if (!seconds) return '—';
  const hrs = Math.floor(seconds / 3600);
  const mins = Math.floor((seconds % 3600) / 60);
  const secs = Math.floor(seconds % 60);
  if (hrs > 0) return `${hrs}h ${mins}m`;
  return `${mins}m ${secs}s`;
}

function formatFileName(path: string): string {
  const parts = path.replace(/\\/g, '/').split('/');
  return parts[parts.length - 1] || path;
}

function formatDate(iso: string): string {
  try {
    const d = new Date(iso);
    return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
  } catch {
    return iso;
  }
}

function StatusBadge({ status }: { status: string }) {
  const colors: Record<string, { bg: string; text: string }> = {
    pending: { bg: 'rgba(255, 193, 7, 0.15)', text: '#ffc107' },
    analyzing: { bg: 'rgba(33, 150, 243, 0.15)', text: '#2196f3' },
    analyzed: { bg: 'rgba(76, 175, 80, 0.15)', text: '#4caf50' },
    exporting: { bg: 'rgba(156, 39, 176, 0.15)', text: '#9c27b0' },
    done: { bg: 'rgba(76, 175, 80, 0.15)', text: '#4caf50' },
    failed: { bg: 'rgba(244, 67, 54, 0.15)', text: '#f44336' },
  };
  const c = colors[status] || colors.pending;
  return (
    <span style={{
      padding: '2px 8px', borderRadius: '4px',
      fontSize: '0.7rem', fontWeight: 600,
      backgroundColor: c.bg, color: c.text, textTransform: 'uppercase',
    }}>
      {status}
    </span>
  );
}

interface SessionListProps {
  sessions: SFSession[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  onDelete: (id: string) => void;
}

export function SessionList({ sessions, selectedId, onSelect, onDelete }: SessionListProps) {
  if (sessions.length === 0) {
    return (
      <div style={{
        padding: '2rem', textAlign: 'center',
        color: 'var(--text-muted)', fontSize: '0.85rem',
      }}>
        No sessions yet. Analyze a scrolling session to get started.
      </div>
    );
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
      {sessions.map((session) => (
        <div
          key={session.id}
          onClick={() => onSelect(session.id)}
          style={{
            padding: '0.75rem 1rem',
            background: selectedId === session.id ? 'var(--bg-tertiary)' : 'var(--bg-card)',
            border: selectedId === session.id
              ? '1px solid var(--accent-primary)'
              : '1px solid var(--border-color)',
            borderRadius: '8px',
            cursor: 'pointer',
            transition: 'all var(--transition-fast)',
          }}
        >
          <div style={{
            display: 'flex', justifyContent: 'space-between',
            alignItems: 'center', marginBottom: '0.25rem',
          }}>
            <span style={{
              fontSize: '0.85rem', fontWeight: 600,
              color: 'var(--text-primary)',
              overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
              maxWidth: '200px',
            }}>
              {formatFileName(session.file_path)}
            </span>
            <StatusBadge status={session.status} />
          </div>

          <div style={{
            display: 'flex', gap: '1rem', fontSize: '0.75rem',
            color: 'var(--text-secondary)',
          }}>
            <span>{formatDuration(session.duration)}</span>
            <span>{session.clip_count} clips</span>
            <span>{formatDate(session.created_at)}</span>
          </div>

          {session.error_message && (
            <div style={{
              marginTop: '0.25rem', fontSize: '0.7rem',
              color: 'var(--error)',
            }}>
              {session.error_message}
            </div>
          )}

          <button
            onClick={(e) => { e.stopPropagation(); onDelete(session.id); }}
            style={{
              marginTop: '0.5rem', padding: '2px 8px',
              background: 'rgba(244, 67, 54, 0.1)',
              border: '1px solid rgba(244, 67, 54, 0.3)',
              borderRadius: '4px', color: '#f44336',
              fontSize: '0.7rem', cursor: 'pointer',
            }}
          >
            Delete
          </button>
        </div>
      ))}
    </div>
  );
}
