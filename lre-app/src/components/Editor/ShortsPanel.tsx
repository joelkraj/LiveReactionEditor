import { useEditorStore } from '../../stores/editorStore';
import { useShortsStore, ShortCandidate } from '../../stores/shortsStore';

function formatTime(s: number): string {
  const m = Math.floor(s / 60);
  const sec = Math.floor(s % 60);
  return `${m}:${sec.toString().padStart(2, '0')}`;
}

const CATEGORY_COLORS: Record<string, string> = {
  shocked: '#ef4444',
  funny: '#f59e0b',
  hype: '#22c55e',
  disagreement: '#f97316',
  vindicated: '#8b5cf6',
  wholesome: '#34d399',
  cringe: '#fb923c',
  intense: '#ec4899',
  rant: '#f87171',
  reaction: '#60a5fa',
};

const GOAL_COLORS: Record<string, string> = {
  viral: '#f59e0b',
  subscribe: '#a78bfa',
  funnel: '#60a5fa',
};

const STRUCTURE_LABELS: Record<string, string> = {
  cold_open: 'Cold Open',
  buildup: 'Buildup',
  hot_take: 'Hot Take',
  prediction: 'Prediction',
  compilation: 'Compilation',
  cliffhanger: 'Cliffhanger',
};

function ScoreBadge({ score, isLLM }: { score: number; isLLM: boolean }) {
  // LLM scores are 0-100, energy scores are 0-1
  const display = isLLM ? Math.round(score) : Math.round(score * 100);
  const color = display >= 70 ? '#22c55e' : display >= 50 ? '#f59e0b' : '#ef4444';
  return (
    <span style={{
      background: color,
      color: '#000',
      padding: '2px 8px',
      borderRadius: '10px',
      fontWeight: 700,
      fontSize: '0.75rem',
    }}>
      {display}
    </span>
  );
}

function MiniBar({ label, value, max = 10 }: { label: string; value: number; max?: number }) {
  const pct = Math.min(100, (value / max) * 100);
  const color = pct >= 70 ? '#22c55e' : pct >= 50 ? '#f59e0b' : '#ef4444';
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: '4px', fontSize: '0.65rem' }}>
      <span style={{ color: '#777', width: '60px', textAlign: 'right' }}>{label}</span>
      <div style={{ flex: 1, height: '4px', background: 'rgba(255,255,255,0.08)', borderRadius: '2px' }}>
        <div style={{ width: `${pct}%`, height: '100%', background: color, borderRadius: '2px' }} />
      </div>
      <span style={{ color: '#888', width: '16px' }}>{value}</span>
    </div>
  );
}

function CategoryTag({ category }: { category: string }) {
  const color = CATEGORY_COLORS[category] || '#60a5fa';
  return (
    <span style={{
      border: `1px solid ${color}`,
      color,
      padding: '1px 8px',
      borderRadius: '10px',
      fontSize: '0.7rem',
      textTransform: 'capitalize',
    }}>
      {category}
    </span>
  );
}

function CandidateCard({
  candidate,
  isSelected,
  onSelect,
  onSeek,
  onExport,
  exportStatus,
}: {
  candidate: ShortCandidate;
  isSelected: boolean;
  onSelect: () => void;
  onSeek: (time: number) => void;
  onExport: () => void;
  exportStatus?: { status: string; progress: number; stage: string; error: string | null; outputPath: string | null };
}) {
  const isLLM = candidate.title !== undefined && candidate.title !== '';

  return (
    <div
      onClick={onSelect}
      style={{
        background: isSelected ? 'rgba(124, 58, 237, 0.15)' : 'rgba(255,255,255,0.03)',
        border: isSelected ? '1px solid rgba(124, 58, 237, 0.5)' : '1px solid rgba(255,255,255,0.08)',
        borderRadius: '8px',
        padding: '12px',
        cursor: 'pointer',
        transition: 'all 0.15s ease',
      }}
    >
      {/* Header row */}
      <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '6px' }}>
        <span style={{ fontWeight: 700, fontSize: '0.9rem', color: '#fff' }}>
          #{candidate.rank}
        </span>
        <ScoreBadge score={candidate.score} isLLM={isLLM} />
        <CategoryTag category={candidate.category} />
        <span style={{ marginLeft: 'auto', color: '#888', fontSize: '0.75rem' }}>
          {formatTime(candidate.clip_start)} → {formatTime(candidate.clip_end)} ({candidate.duration}s)
        </span>
      </div>

      {/* LLM title */}
      {isLLM && candidate.title && (
        <div style={{ color: '#e2e8f0', fontWeight: 600, fontSize: '0.85rem', marginBottom: '4px' }}>
          "{candidate.title}"
        </div>
      )}

      {/* Structure + Goal tags */}
      {isLLM && (candidate.structure || candidate.goal) && (
        <div style={{ display: 'flex', gap: '6px', marginBottom: '4px', flexWrap: 'wrap' }}>
          {candidate.structure && (
            <span style={{ background: 'rgba(255,255,255,0.08)', color: '#ccc', padding: '1px 6px', borderRadius: '4px', fontSize: '0.65rem' }}>
              {STRUCTURE_LABELS[candidate.structure] || candidate.structure}
            </span>
          )}
          {candidate.goal && (
            <span style={{ border: `1px solid ${GOAL_COLORS[candidate.goal] || '#888'}`, color: GOAL_COLORS[candidate.goal] || '#888', padding: '1px 6px', borderRadius: '4px', fontSize: '0.65rem', textTransform: 'uppercase', fontWeight: 600 }}>
              {candidate.goal}
            </span>
          )}
        </div>
      )}

      {/* LLM why */}
      {isLLM && candidate.why && (
        <div style={{ color: '#a78bfa', fontSize: '0.75rem', marginBottom: '4px' }}>
          {candidate.why}
        </div>
      )}

      {/* Hook + Caption overlay */}
      {isLLM && candidate.hook_text && (
        <div style={{ color: '#888', fontSize: '0.7rem', marginBottom: '2px' }}>
          Hook: {candidate.hook_text}
        </div>
      )}
      {isLLM && candidate.caption_overlay && (
        <div style={{ color: '#666', fontSize: '0.65rem', fontStyle: 'italic', marginBottom: '4px' }}>
          Caption: "{candidate.caption_overlay}"
        </div>
      )}

      {/* Reaction text */}
      {candidate.reaction_text && (
        <div style={{
          color: '#ccc',
          fontSize: '0.8rem',
          lineHeight: 1.4,
          marginBottom: '4px',
          maxHeight: '2.8em',
          overflow: 'hidden',
        }}>
          <span style={{ color: '#22c55e', fontWeight: 600 }}>Creator: </span>
          "{candidate.reaction_text}"
        </div>
      )}

      {/* Setup text */}
      {candidate.setup_text && (
        <div style={{
          color: '#999',
          fontSize: '0.75rem',
          lineHeight: 1.4,
          maxHeight: '2.8em',
          overflow: 'hidden',
        }}>
          <span style={{ color: '#60a5fa', fontWeight: 600 }}>Setup: </span>
          "{candidate.setup_text}"
        </div>
      )}

      {/* LLM score breakdown */}
      {isLLM && candidate.hook_score != null && isSelected && (
        <div style={{ marginTop: '8px', display: 'flex', flexDirection: 'column', gap: '3px' }}>
          <MiniBar label="Hook" value={candidate.hook_score!} />
          <MiniBar label="Story" value={candidate.story_score!} />
          <MiniBar label="Personality" value={candidate.personality_score!} />
          <MiniBar label="Replay" value={candidate.replay_score!} />
          <MiniBar label="Curiosity" value={candidate.curiosity_score!} />
        </div>
      )}

      {/* Segments (non-contiguous editing) */}
      {isLLM && candidate.segments && candidate.segments.length > 1 && isSelected && (
        <div style={{ marginTop: '6px', fontSize: '0.65rem', color: '#777' }}>
          <span style={{ fontWeight: 600, color: '#888' }}>Segments:</span>
          {candidate.segments.map((seg, si) => (
            <span
              key={si}
              onClick={(e) => { e.stopPropagation(); onSeek(seg.start); }}
              style={{ marginLeft: '6px', cursor: 'pointer', color: '#a78bfa', textDecoration: 'underline' }}
            >
              {seg.label} {formatTime(seg.start)}-{formatTime(seg.end)}
            </span>
          ))}
        </div>
      )}

      {/* Export status */}
      {exportStatus && exportStatus.status === 'exporting' && (
        <div style={{ marginTop: '8px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.65rem', color: '#a78bfa', marginBottom: '3px' }}>
            <span>{exportStatus.stage}</span>
            <span>{exportStatus.progress}%</span>
          </div>
          <div style={{ height: '3px', background: 'rgba(255,255,255,0.08)', borderRadius: '2px' }}>
            <div style={{ width: `${exportStatus.progress}%`, height: '100%', background: '#a78bfa', borderRadius: '2px', transition: 'width 0.3s ease' }} />
          </div>
        </div>
      )}
      {exportStatus && exportStatus.status === 'done' && (
        <div style={{ marginTop: '6px', fontSize: '0.7rem', color: '#22c55e', fontWeight: 600 }}>
          Exported successfully
        </div>
      )}
      {exportStatus && exportStatus.status === 'error' && (
        <div style={{ marginTop: '6px', fontSize: '0.7rem', color: '#ef4444' }}>
          Export failed: {exportStatus.error}
        </div>
      )}

      {/* Actions */}
      <div style={{ display: 'flex', gap: '6px', marginTop: '8px' }}>
        <button
          className="btn btn-ghost btn-small"
          onClick={(e) => { e.stopPropagation(); onSeek(candidate.clip_start); }}
          style={{ fontSize: '0.7rem' }}
        >
          ▶ Start
        </button>
        <button
          className="btn btn-ghost btn-small"
          onClick={(e) => { e.stopPropagation(); onSeek(candidate.thumbnail_time); }}
          style={{ fontSize: '0.7rem' }}
        >
          ⚡ Peak
        </button>
        <button
          className="btn btn-ghost btn-small"
          onClick={(e) => { e.stopPropagation(); onSeek(candidate.clip_end - 2); }}
          style={{ fontSize: '0.7rem' }}
        >
          ⏭ End
        </button>
        <button
          className="btn btn-primary btn-small"
          onClick={(e) => { e.stopPropagation(); onExport(); }}
          disabled={exportStatus?.status === 'exporting'}
          style={{ fontSize: '0.7rem', marginLeft: 'auto' }}
        >
          {exportStatus?.status === 'exporting' ? 'Exporting...'
            : exportStatus?.status === 'done' ? 'Re-export'
            : 'Export 9:16'}
        </button>
      </div>
    </div>
  );
}

export function ShortsPanel() {
  const { videoPath, videoMeta, micTrack, desktopTrack, webcamRegions, seekPreview } = useEditorStore();
  const {
    status, candidates, stats, error, selectedIndex, exportStates,
    shortsDesktopRegion, isDrawingShortsDesktop,
    analyzeShorts, exportShort, selectCandidate, reset,
    setDrawingShortsDesktop, setShortsDesktopRegion,
  } = useShortsStore();

  if (!videoPath || !videoMeta) return null;

  const handleAnalyze = () => {
    analyzeShorts(videoPath, micTrack ?? 0, desktopTrack ?? -1);
  };

  const handleExport = (candidateIndex: number) => {
    const candidate = candidates[candidateIndex];
    if (!candidate || !videoPath) return;

    // Build output path next to source video
    const baseName = videoPath.replace(/\.[^.]+$/, '');
    const safeTitle = (candidate.title || `short_${candidate.rank}`)
      .replace(/[^a-zA-Z0-9_-]/g, '_').substring(0, 40);
    const outputPath = `${baseName}_short_${candidate.rank}_${safeTitle}.mp4`;

    // Get first webcam region for split-screen (or null)
    const wcRegion = webcamRegions.length > 0
      ? { x: webcamRegions[0].x, y: webcamRegions[0].y, w: webcamRegions[0].w, h: webcamRegions[0].h }
      : null;

    exportShort(
      candidateIndex,
      videoPath,
      outputPath,
      wcRegion,
      micTrack ?? 0,
      desktopTrack ?? -1,
      videoMeta.width,
      videoMeta.height,
    );
  };

  return (
    <div className="card" style={{ marginTop: '1rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '0.75rem' }}>
        <h3 style={{ margin: 0, fontSize: '1rem', color: '#fff' }}>
          Shorts Generator
        </h3>
        {status === 'complete' && (
          <button className="btn btn-ghost btn-small" onClick={reset} style={{ fontSize: '0.7rem' }}>
            Reset
          </button>
        )}
      </div>

      {/* Idle state */}
      {status === 'idle' && (
        <div style={{ textAlign: 'center', padding: '1rem 0' }}>
          <p style={{ color: '#888', fontSize: '0.85rem', marginBottom: '0.75rem' }}>
            Find the best reaction moments for YouTube Shorts / TikTok.
            <br />
            <span style={{ fontSize: '0.75rem', color: '#666' }}>
              Uses AI transcription to detect setup → reaction patterns.
            </span>
          </p>
          <button className="btn btn-primary" onClick={handleAnalyze}>
            Find Shorts
          </button>
        </div>
      )}

      {/* Analyzing */}
      {status === 'analyzing' && (
        <div style={{ textAlign: 'center', padding: '1.5rem 0' }}>
          <div className="loading-spinner" style={{ margin: '0 auto 0.75rem' }} />
          <p style={{ color: '#a78bfa', fontSize: '0.85rem', fontWeight: 600 }}>
            Analyzing video for viral moments...
          </p>
          <p style={{ color: '#666', fontSize: '0.75rem' }}>
            Pass 1: Whisper transcription + LLM viral moment detection
            <br />Pass 2: Vision AI smart crop analysis
            <br />This may take 2-3 minutes depending on video length.
          </p>
        </div>
      )}

      {/* Error */}
      {status === 'error' && (
        <div style={{ textAlign: 'center', padding: '1rem 0' }}>
          <p style={{ color: '#ef4444', fontSize: '0.85rem', marginBottom: '0.5rem' }}>
            Analysis failed
          </p>
          <p style={{ color: '#888', fontSize: '0.75rem', marginBottom: '0.75rem' }}>
            {error}
          </p>
          <button className="btn btn-secondary" onClick={handleAnalyze}>
            Retry
          </button>
        </div>
      )}

      {/* Results */}
      {status === 'complete' && (
        <div>
          {/* Stats summary */}
          {stats && (
            <div style={{
              display: 'flex', gap: '1rem', marginBottom: '0.75rem',
              fontSize: '0.75rem', color: '#888',
            }}>
              <span>{stats.events_detected} reactions found</span>
              <span>{stats.mic_words} mic words</span>
              {stats.desktop_words > 0 && <span>{stats.desktop_words} desktop words</span>}
              <span>{stats.webcam_pct}% webcam</span>
              {stats.llm_scored && <span style={{ color: '#a78bfa' }}>AI scored</span>}
            </div>
          )}

          {/* Desktop region selector */}
          <div style={{
            display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '8px',
            padding: '8px 10px',
            background: 'rgba(245,158,11,0.06)',
            border: '1px solid rgba(245,158,11,0.2)',
            borderRadius: '6px',
          }}>
            <span style={{ fontSize: '0.75rem', color: '#f59e0b', fontWeight: 600, whiteSpace: 'nowrap' }}>
              Desktop Region
            </span>
            {shortsDesktopRegion ? (
              <>
                <span style={{ fontSize: '0.7rem', color: '#888' }}>
                  {shortsDesktopRegion.w}×{shortsDesktopRegion.h} @ ({shortsDesktopRegion.x},{shortsDesktopRegion.y})
                </span>
                <button
                  className="btn btn-ghost btn-small"
                  onClick={() => setDrawingShortsDesktop(true)}
                  style={{ fontSize: '0.65rem', marginLeft: 'auto' }}
                >
                  Redraw
                </button>
                <button
                  className="btn btn-ghost btn-small"
                  onClick={() => setShortsDesktopRegion(null)}
                  style={{ fontSize: '0.65rem', color: '#ef4444' }}
                >
                  ✕
                </button>
              </>
            ) : isDrawingShortsDesktop ? (
              <>
                <span style={{ fontSize: '0.7rem', color: '#f59e0b', fontStyle: 'italic' }}>
                  Draw on video preview...
                </span>
                <button
                  className="btn btn-ghost btn-small"
                  onClick={() => setDrawingShortsDesktop(false)}
                  style={{ fontSize: '0.65rem', marginLeft: 'auto' }}
                >
                  Cancel
                </button>
              </>
            ) : (
              <>
                <span style={{ fontSize: '0.65rem', color: '#666' }}>
                  Select the content area to show in shorts
                </span>
                <button
                  className="btn btn-secondary btn-small"
                  onClick={() => setDrawingShortsDesktop(true)}
                  style={{ fontSize: '0.65rem', marginLeft: 'auto' }}
                >
                  Select Region
                </button>
              </>
            )}
          </div>

          {/* Candidates */}
          {candidates.length === 0 ? (
            <div style={{ textAlign: 'center', padding: '1rem', color: '#888' }}>
              <p>No strong reaction moments detected.</p>
              <p style={{ fontSize: '0.75rem', color: '#666' }}>
                Try a video with more expressive reactions or energy spikes.
              </p>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
              {candidates.map((c, i) => (
                <CandidateCard
                  key={i}
                  candidate={c}
                  isSelected={selectedIndex === i}
                  onSelect={() => selectCandidate(i)}
                  onSeek={(time) => seekPreview(time)}
                  onExport={() => handleExport(i)}
                  exportStatus={exportStates[i]}
                />
              ))}
            </div>
          )}

          {/* Re-analyze button */}
          <div style={{ textAlign: 'center', marginTop: '0.75rem' }}>
            <button className="btn btn-ghost btn-small" onClick={handleAnalyze}>
              Re-analyze
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
