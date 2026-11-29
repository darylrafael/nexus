'use client';

import { useMemo, useState } from 'react';

export default function SessionScrubber({
  reviews = [],
  selectedDate,
  onSelectDate,
  latestDate,
  formatHeaderDate,
  formatPct,
}) {
  const [hoveredDate, setHoveredDate] = useState(null);

  const chronological = useMemo(() => {
    return [...reviews].sort((a, b) => a.date.localeCompare(b.date));
  }, [reviews]);

  const activeDate = selectedDate || latestDate || reviews[0]?.date;
  const activeReview = useMemo(() => {
    const target = hoveredDate || activeDate;
    return reviews.find((r) => r.date === target) || reviews[0] || null;
  }, [reviews, hoveredDate, activeDate]);

  // Reviews array is newest-first: older is idx + 1, newer is idx - 1
  const currentNewestFirstIdx = useMemo(() => {
    const idx = reviews.findIndex((r) => r.date === activeDate);
    return idx >= 0 ? idx : 0;
  }, [reviews, activeDate]);

  const hasOlder = currentNewestFirstIdx < reviews.length - 1;
  const hasNewer = currentNewestFirstIdx > 0;
  const isHistorical = Boolean(latestDate && activeDate && activeDate !== latestDate);

  if (chronological.length === 0) return null;

  const firstShort = formatHeaderDate(chronological[0]?.date);
  const lastShort = formatHeaderDate(chronological[chronological.length - 1]?.date);

  const pct = Number(activeReview?.ihsg_actual_pct);
  const pctValid = activeReview && !activeReview.isPendingReview && Number.isFinite(pct);

  let statusColor = 'var(--text-tertiary)';
  let statusText = 'Pending';
  if (activeReview?.isPendingReview) {
    statusColor = 'var(--warning-text)';
    statusText = 'Live';
  } else if (activeReview?.ihsg_correct === true) {
    statusColor = 'var(--matched-text)';
    statusText = 'Matched';
  } else if (activeReview?.ihsg_correct === false) {
    statusColor = 'var(--missed-text)';
    statusText = 'Missed';
  }

  return (
    <section className="stage-card scrubber-card" aria-label="Trading session timeline scrubber">
      <div className="scrubber-top">
        <div className="scrubber-title-wrap">
          <span className="scrubber-title">Accountability timeline ({chronological.length} sessions)</span>
          {activeReview && (
            <span className="scrubber-readout tnum">
              <strong style={{ color: 'var(--text-primary)' }}>{formatHeaderDate(activeReview.date)}</strong>
              {' · '}
              <span style={{ color: pctValid ? (pct >= 0 ? 'var(--matched-text)' : 'var(--missed-text)') : 'var(--text-tertiary)' }}>
                {pctValid ? formatPct(pct) : 'Pending'}
              </span>
              {' · '}
              <span style={{ color: statusColor, fontWeight: 600 }}>{statusText}</span>
              {!activeReview.isPendingReview && activeReview.accuracy_score != null && (
                <span style={{ color: 'var(--text-tertiary)' }}> ({Math.round(Number(activeReview.accuracy_score))}%)</span>
              )}
            </span>
          )}
        </div>

        <div className="scrubber-nav-group">
          <button
            type="button"
            className="scrubber-step-btn"
            disabled={!hasOlder}
            onClick={() => hasOlder && onSelectDate(reviews[currentNewestFirstIdx + 1].date)}
            title="Step to previous trading session"
            aria-label="Older session"
          >
            ← Older
          </button>
          <button
            type="button"
            className="scrubber-step-btn"
            disabled={!hasNewer}
            onClick={() => hasNewer && onSelectDate(reviews[currentNewestFirstIdx - 1].date)}
            title="Step to next trading session"
            aria-label="Newer session"
          >
            Newer →
          </button>
          {isHistorical && (
            <button
              type="button"
              className="scrubber-step-btn"
              style={{ color: 'var(--accent-brand)', borderColor: 'var(--accent-border)', backgroundColor: 'var(--accent-soft)' }}
              onClick={() => onSelectDate(null)}
            >
              Latest
            </button>
          )}
        </div>
      </div>

      <div className="scrubber-track-wrap">
        <span className="scrubber-edge-date tnum">{firstShort}</span>
        <div className="scrubber-track" role="listbox" aria-label="Select trading session">
          {chronological.map((r) => {
            const val = Number(r.ihsg_actual_pct || 0);
            const mag = Math.round(Math.min(24, Math.max(5, Math.sqrt(Math.abs(val) || 0.35) * 8.5)));
            const isUp = val >= 0;
            const isSelected = r.date === activeDate;
            const barColor = r.isPendingReview
              ? 'var(--warning-text)'
              : r.ihsg_correct
                ? 'var(--matched-text)'
                : 'var(--missed-text)';

            return (
              <button
                key={r.date}
                type="button"
                role="option"
                aria-selected={isSelected}
                className="scrubber-col"
                onClick={() => onSelectDate(r.date)}
                onMouseEnter={() => setHoveredDate(r.date)}
                onMouseLeave={() => setHoveredDate(null)}
                title={`${formatHeaderDate(r.date)}: ${r.isPendingReview ? 'Live' : `${formatPct(val)} · ${r.ihsg_correct ? 'Matched' : 'Missed'}`}`}
              >
                <div className="scrubber-half-up">
                  {isUp && (
                    <div
                      className="scrubber-bar is-up"
                      style={{
                        height: `${mag}px`,
                        backgroundColor: barColor,
                        opacity: isSelected ? 1 : 0.45,
                      }}
                    />
                  )}
                </div>
                <div className="scrubber-axis" />
                <div className="scrubber-half-down">
                  {!isUp && (
                    <div
                      className="scrubber-bar is-down"
                      style={{
                        height: `${mag}px`,
                        backgroundColor: barColor,
                        opacity: isSelected ? 1 : 0.45,
                      }}
                    />
                  )}
                </div>
                {isSelected && <span className="scrubber-active-dot" aria-hidden="true" />}
              </button>
            );
          })}
        </div>
        <span className="scrubber-edge-date tnum">{lastShort}</span>
      </div>
    </section>
  );
}
