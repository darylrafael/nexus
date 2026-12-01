'use client';

import { useEffect, useMemo, useRef, useState } from 'react';

export default function CommandPalette({
  isOpen,
  onClose,
  reviews = [],
  onSelectSession,
  onSelectView,
  theme,
  onToggleTheme,
  onOpenPayoff,
  onOpenDrawer,
  formatHeaderDate,
  formatPct,
}) {
  const [query, setQuery] = useState('');
  const inputRef = useRef(null);

  useEffect(() => {
    if (!isOpen) return;
    const timer = setTimeout(() => {
      if (inputRef.current) inputRef.current.focus();
    }, 20);
    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        setQuery('');
        onClose();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => {
      clearTimeout(timer);
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [isOpen, onClose]);

  const handleClose = () => {
    setQuery('');
    onClose();
  };

  const items = useMemo(() => {
    const q = query.trim().toLowerCase();

    const quickActions = [
      {
        id: 'act-theme',
        type: 'action',
        title: `Switch to ${theme === 'dark' ? 'Light (Porcelain)' : 'Dark (Espresso)'} mode`,
        subtitle: 'Appearance preference',
        run: () => onToggleTheme(),
      },
      {
        id: 'act-payoff',
        type: 'action',
        title: 'Inspect cumulative payoff trajectory',
        subtitle: 'Long-Only vs Theoretical L/S equity curve',
        run: () => onOpenPayoff(),
      },
      {
        id: 'act-memory',
        type: 'action',
        title: 'Open Memory & Heuristics vault',
        subtitle: 'Active rules, blind spot clusters & hygiene gate',
        run: () => onSelectView('lessons'),
      },
      {
        id: 'act-telemetry',
        type: 'action',
        title: 'Open Execution Telemetry ledger',
        subtitle: 'Agent run latencies & LLM failover topology',
        run: () => onSelectView('telemetry'),
      },
      {
        id: 'act-lineage',
        type: 'action',
        title: 'Inspect Cryptographic Lock & Data Lineage',
        subtitle: 'Pre-open SHA-256 & source checks',
        run: () => onOpenDrawer('lineage'),
      },
      {
        id: 'act-status',
        type: 'action',
        title: 'Check Pipeline Automation Status',
        subtitle: 'Cron timetable & staleness monitor',
        run: () => onOpenDrawer('status'),
      },
      {
        id: 'act-guide',
        type: 'action',
        title: 'Read Methodology & Scoring Guide',
        subtitle: '50/30/20 weights, calibration & rules',
        run: () => onOpenDrawer('methodology'),
      },
    ];

    const sessionItems = reviews.map((r) => {
      const labelDate = formatHeaderDate(r.date);
      const status = r.isPendingReview ? 'Live' : r.ihsg_correct ? 'Matched' : 'Missed';
      const pctText = r.isPendingReview || r.ihsg_actual_pct == null ? 'Pending' : formatPct(r.ihsg_actual_pct);
      return {
        id: `sess-${r.date}`,
        type: 'session',
        title: `${labelDate} — IHSG ${pctText}`,
        subtitle: `${status} · Call ${r.ihsg_predicted || 'Neutral'} (${r.ihsg_confidence || '—'}%) · Score ${r.accuracy_score ?? '—'}%`,
        searchBlob: `${r.date} ${labelDate} ${status} ${r.ihsg_predicted || ''} ${r.ihsg_actual || ''}`.toLowerCase(),
        run: () => onSelectSession(r.date),
      };
    });

    if (!q) {
      return [...sessionItems.slice(0, 8), ...quickActions];
    }

    const matchingSessions = sessionItems
      .filter((it) => it.searchBlob.includes(q) || it.title.toLowerCase().includes(q) || it.subtitle.toLowerCase().includes(q))
      .slice(0, 14);
    const matchingActions = quickActions.filter(
      (a) => a.title.toLowerCase().includes(q) || a.subtitle.toLowerCase().includes(q)
    );
    return [...matchingSessions, ...matchingActions];
  }, [query, reviews, theme, formatHeaderDate, formatPct, onToggleTheme, onOpenPayoff, onSelectView, onOpenDrawer, onSelectSession]);

  if (!isOpen) return null;

  return (
    <div className="cmd-overlay" onClick={handleClose} role="dialog" aria-modal="true" aria-label="Search sessions and actions">
      <div className="cmd-dialog" onClick={(e) => e.stopPropagation()}>
        <div className="cmd-input-row">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" style={{ color: 'var(--text-tertiary)', flexShrink: 0 }} aria-hidden="true">
            <circle cx="11" cy="11" r="8" />
            <path d="m21 21-4.3-4.3" />
          </svg>
          <input
            ref={inputRef}
            type="search"
            inputMode="search"
            enterKeyHint="go"
            className="cmd-input"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.nativeEvent?.isComposing && items.length > 0) {
                e.preventDefault();
                items[0].run();
                handleClose();
              }
            }}
            placeholder="Search trading session (e.g. 20 Nov, Matched) or action..."
          />
          <button
            type="button"
            className="cmd-close-btn"
            onClick={handleClose}
            aria-label="Close search"
          >
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
              <path d="M18 6 6 18" />
              <path d="m6 6 12 12" />
            </svg>
          </button>
        </div>

        <div className="cmd-list">
          {items.length === 0 ? (
            <div style={{ padding: '24px 12px', textAlign: 'center', fontSize: '12.5px', color: 'var(--text-tertiary)' }}>
              No matching sessions or actions for &ldquo;{query}&rdquo;
            </div>
          ) : (
            items.map((item) => (
              <button
                key={item.id}
                type="button"
                className="cmd-item"
                onClick={() => {
                  item.run();
                  handleClose();
                }}
              >
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontSize: '13px', fontWeight: 500, color: 'var(--text-primary)' }}>{item.title}</div>
                  <div style={{ fontSize: '11.5px', color: 'var(--text-tertiary)', marginTop: '2px' }}>{item.subtitle}</div>
                </div>
                <svg className="cmd-chevron" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                  <path d="m9 18 6-6-6-6" />
                </svg>
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
