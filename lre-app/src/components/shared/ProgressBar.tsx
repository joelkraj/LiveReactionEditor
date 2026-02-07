interface ProgressBarProps {
  percent: number;
  label?: string;
  showPercent?: boolean;
  size?: 'sm' | 'md' | 'lg';
  color?: 'blue' | 'green' | 'purple';
}

export function ProgressBar({
  percent,
  label,
  showPercent = true,
  size = 'md',
  color = 'blue',
}: ProgressBarProps) {
  const heights = { sm: '4px', md: '8px', lg: '12px' };
  const colors = {
    blue: 'var(--accent)',
    green: '#22c55e',
    purple: '#a855f7',
  };

  return (
    <div className="progress-container">
      {(label || showPercent) && (
        <div className="progress-header">
          {label && <span className="progress-label">{label}</span>}
          {showPercent && <span className="progress-value">{Math.round(percent)}%</span>}
        </div>
      )}
      <div
        className="progress-bar"
        style={{ height: heights[size] }}
      >
        <div
          className="progress-fill"
          style={{
            width: `${Math.min(100, Math.max(0, percent))}%`,
            backgroundColor: colors[color],
            transition: 'width 0.3s ease',
          }}
        />
      </div>
    </div>
  );
}
