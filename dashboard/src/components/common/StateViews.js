'use client';

export function LoadingSkeleton({ message = 'Loading institutional telemetry feeds...' }) {
  return (
    <div className="state-container state-loading">
      <div className="skeleton-pulse-dot" />
      <span className="font-mono text-sm text-muted">{message}</span>
    </div>
  );
}

export function EmptyState({ title = 'No Data Available', message = 'No records match the current criteria or pipeline run.', actionText, onAction }) {
  return (
    <div className="state-container state-empty">
      <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="var(--text-tertiary)" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <polyline points="22 12 16 12 14 15 10 15 8 12 2 12" />
        <path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z" />
      </svg>
      <div className="state-title">{title}</div>
      <p className="state-message font-mono text-xs">{message}</p>
      {actionText && onAction && (
        <button type="button" className="state-action-btn font-mono" style={{ minHeight: '44px' }} onClick={onAction}>
          {actionText}
        </button>
      )}
    </div>
  );
}

export function ErrorState({ title = 'Pipeline Query Error', message = 'Unable to fetch data from backend service.', onRetry }) {
  return (
    <div className="state-container state-error">
      <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="var(--missed-text)" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
        <line x1="12" y1="9" x2="12" y2="13" />
        <line x1="12" y1="17" x2="12.01" y2="17" />
      </svg>
      <div className="state-title text-missed">{title}</div>
      <p className="state-message font-mono text-xs">{message}</p>
      {onRetry && (
        <button type="button" className="state-action-btn state-retry-btn font-mono" style={{ minHeight: '44px', display: 'inline-flex', alignItems: 'center', gap: '6px' }} onClick={onRetry}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8" />
            <path d="M21 3v5h-5" />
          </svg>
          <span>Retry Connection</span>
        </button>
      )}
    </div>
  );
}

export function UnavailableState({ label = 'Unavailable', description = 'Data was not captured or session review is still in progress.' }) {
  return (
    <div className="state-unavailable-inline">
      <span className="state-unavailable-tag font-mono">{label}</span>
      <span className="state-unavailable-desc font-mono text-xs">{description}</span>
    </div>
  );
}
