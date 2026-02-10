import { useRef, useEffect, useCallback } from 'react';
import { useEditorStore } from '../../stores/editorStore';

const WAVEFORM_HEIGHT = 36;
const LABEL_HEIGHT = 14;
const CONTEXT_BAR_HEIGHT = 8;
const SILENCE_BAR_HEIGHT = 6;
const GAP = 3;

const COLOR_MIC = '#22c55e';           // green
const COLOR_DESKTOP = '#60a5fa';       // blue
const COLOR_CONTEXT_WEBCAM = '#22c55e';
const COLOR_CONTEXT_DESKTOP = '#3b82f6';
const COLOR_SILENCE_CUT = 'rgba(239, 68, 68, 0.8)';
const COLOR_PLAYHEAD = '#ffffff';
const COLOR_LABEL = '#888888';

export function Timeline() {
  const {
    segments, silenceCuts, waveform,
    videoMeta, previewTimestamp, seekPreview,
  } = useEditorStore();

  const canvasRef = useRef<HTMLCanvasElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  if (!videoMeta) return null;

  const duration = videoMeta.duration;
  const hasDesktop = waveform ? waveform.desktop_rms.some(v => v > 0) : false;

  const handleClick = useCallback((e: React.MouseEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const percent = x / rect.width;
    seekPreview(percent * duration);
  }, [duration, seekPreview]);

  useEffect(() => {
    const canvas = canvasRef.current;
    const container = containerRef.current;
    if (!canvas || !container) return;

    const dpr = window.devicePixelRatio || 1;
    const w = container.clientWidth;

    // Calculate total height
    let totalH = 0;
    if (waveform) {
      totalH += LABEL_HEIGHT + WAVEFORM_HEIGHT; // Mic row
      if (hasDesktop) totalH += GAP + LABEL_HEIGHT + WAVEFORM_HEIGHT; // Desktop row
    }
    totalH += GAP + CONTEXT_BAR_HEIGHT; // Context bar
    totalH += GAP + SILENCE_BAR_HEIGHT; // Silence bar

    canvas.width = w * dpr;
    canvas.height = totalH * dpr;
    canvas.style.width = `${w}px`;
    canvas.style.height = `${totalH}px`;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, w, totalH);

    let yOffset = 0;

    if (waveform && waveform.mic_rms.length > 0) {
      // --- Mic label ---
      ctx.fillStyle = COLOR_LABEL;
      ctx.font = '10px Inter, system-ui, sans-serif';
      ctx.fillText('Mic', 2, yOffset + 10);
      yOffset += LABEL_HEIGHT;

      // --- Mic waveform ---
      const samples = waveform.mic_rms;
      const maxVal = Math.max(...samples, 0.001);
      const barW = w / samples.length;
      for (let i = 0; i < samples.length; i++) {
        const norm = samples[i] / maxVal;
        const barH = Math.max(1, norm * WAVEFORM_HEIGHT);
        ctx.fillStyle = COLOR_MIC;
        ctx.fillRect(i * barW, yOffset + WAVEFORM_HEIGHT - barH, barW + 0.5, barH);
      }
      yOffset += WAVEFORM_HEIGHT;

      // --- Desktop waveform (only if there's actual desktop audio) ---
      if (hasDesktop) {
        yOffset += GAP;
        ctx.fillStyle = COLOR_LABEL;
        ctx.fillText('Desktop', 2, yOffset + 10);
        yOffset += LABEL_HEIGHT;

        const dSamples = waveform.desktop_rms;
        const dMax = Math.max(...dSamples, 0.001);
        const dBarW = w / dSamples.length;
        for (let i = 0; i < dSamples.length; i++) {
          const norm = dSamples[i] / dMax;
          const barH = Math.max(1, norm * WAVEFORM_HEIGHT);
          ctx.fillStyle = COLOR_DESKTOP;
          ctx.fillRect(i * dBarW, yOffset + WAVEFORM_HEIGHT - barH, dBarW + 0.5, barH);
        }
        yOffset += WAVEFORM_HEIGHT;
      }
    }

    // --- Context bar ---
    yOffset += GAP;
    if (waveform && waveform.context.length > 0) {
      const contexts = waveform.context;
      const barW = w / contexts.length;
      for (let i = 0; i < contexts.length; i++) {
        ctx.fillStyle = contexts[i] === 'webcam' ? COLOR_CONTEXT_WEBCAM : COLOR_CONTEXT_DESKTOP;
        ctx.fillRect(i * barW, yOffset, barW + 0.5, CONTEXT_BAR_HEIGHT);
      }
    } else if (segments.length > 0) {
      for (const seg of segments) {
        const x = (seg.start / duration) * w;
        const segW = ((seg.end - seg.start) / duration) * w;
        ctx.fillStyle = seg.context === 'webcam' ? COLOR_CONTEXT_WEBCAM : COLOR_CONTEXT_DESKTOP;
        ctx.fillRect(x, yOffset, segW, CONTEXT_BAR_HEIGHT);
      }
    }
    yOffset += CONTEXT_BAR_HEIGHT + GAP;

    // --- Silence cuts bar ---
    ctx.fillStyle = 'rgba(255,255,255,0.05)';
    ctx.fillRect(0, yOffset, w, SILENCE_BAR_HEIGHT);
    for (const cut of silenceCuts) {
      const x = (cut.start / duration) * w;
      const cutW = ((cut.end - cut.start) / duration) * w;
      ctx.fillStyle = COLOR_SILENCE_CUT;
      ctx.fillRect(x, yOffset, Math.max(cutW, 1), SILENCE_BAR_HEIGHT);
    }
    yOffset += SILENCE_BAR_HEIGHT;

    // --- Playhead ---
    const px = (previewTimestamp / duration) * w;
    ctx.fillStyle = COLOR_PLAYHEAD;
    ctx.fillRect(px - 1, 0, 2, totalH);

  }, [waveform, segments, silenceCuts, duration, previewTimestamp, hasDesktop]);

  // Calculate height for container sizing
  let totalH = 0;
  if (waveform) {
    totalH += LABEL_HEIGHT + WAVEFORM_HEIGHT;
    if (hasDesktop) totalH += GAP + LABEL_HEIGHT + WAVEFORM_HEIGHT;
  }
  totalH += GAP + CONTEXT_BAR_HEIGHT + GAP + SILENCE_BAR_HEIGHT;

  return (
    <div className="timeline-container">
      <div style={{
        display: 'flex', gap: '1rem', fontSize: '0.7rem', color: '#777',
        marginBottom: '0.3rem',
      }}>
        <span><span style={{ color: COLOR_MIC }}>■</span> Mic audio</span>
        {hasDesktop && <span><span style={{ color: COLOR_DESKTOP }}>■</span> Desktop audio</span>}
        <span><span style={{ color: COLOR_CONTEXT_WEBCAM }}>■</span> Webcam context</span>
        <span><span style={{ color: COLOR_CONTEXT_DESKTOP }}>■</span> Desktop context</span>
        <span><span style={{ color: COLOR_SILENCE_CUT }}>■</span> Silence cuts</span>
      </div>
      <div
        ref={containerRef}
        onClick={handleClick}
        style={{
          position: 'relative', cursor: 'pointer', borderRadius: '6px',
          overflow: 'hidden', background: '#1a1a1a', height: `${totalH}px`,
        }}
      >
        <canvas ref={canvasRef} style={{ display: 'block' }} />
      </div>
    </div>
  );
}
