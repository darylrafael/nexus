'use client';

function formatWibTimeLabel(isoStr) {
  if (!isoStr) return '06:55 WIB';
  const raw = String(isoStr).trim();
  if (!raw.includes('T') && !raw.includes(' ')) return '06:55 WIB';
  const d = new Date(raw);
  if (Number.isNaN(d.getTime())) return '06:55 WIB';
  try {
    const timePart = new Intl.DateTimeFormat('en-GB', {
      timeZone: 'Asia/Jakarta',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    }).format(d);
    return `${timePart} WIB`;
  } catch {
    return '06:55 WIB';
  }
}

function CallDirectionIcon({ variant }) {
  if (variant === 'bullish') {
    return (
      <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M7 17 17 7" />
        <path d="M8 7h9v9" />
      </svg>
    );
  }
  if (variant === 'bearish') {
    return (
      <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M7 7 17 17" />
        <path d="M17 8v9H8" />
      </svg>
    );
  }
  if (variant === 'insufficient') {
    return (
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
        <line x1="12" y1="9" x2="12" y2="13" />
        <line x1="12" y1="17" x2="12.01" y2="17" />
      </svg>
    );
  }
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <line x1="5" y1="12" x2="19" y2="12" />
    </svg>
  );
}

function VerdictIcon({ state }) {
  if (state === 'matched') {
    return (
      <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <polyline points="20 6 9 17 4 12" />
      </svg>
    );
  }
  if (state === 'missed') {
    return (
      <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M18 6 6 18" />
        <path d="m6 6 12 12" />
      </svg>
    );
  }
  if (state === 'insufficient') {
    return (
      <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <circle cx="12" cy="12" r="10" />
        <line x1="12" y1="8" x2="12" y2="12" />
        <line x1="12" y1="16" x2="12.01" y2="16" />
      </svg>
    );
  }
  return (
    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="12" r="10" />
      <polyline points="12 6 12 12 16 14" />
    </svg>
  );
}

export default function ConfrontationHero({
  review,
  calibratedConfidencePct,
  onOpenLineage,
  formatHeaderDate,
  formatNumber,
  formatPct,
  formatFlowLabel,
}) {
  if (!review) return null;

  const isPending = Boolean(review.isPendingReview);
  const isMatched = review.ihsg_correct === true;
  const predStatus = String(review.prediction_status || 'ok').toLowerCase();
  const predRaw = String(review.ihsg_predicted || 'Insufficient Data');
  const predLower = predRaw.toLowerCase();
  const isInsufficient = predStatus === 'insufficient_data' || predLower.includes('insufficient');
  const isDegraded = predStatus === 'degraded';
  const degradedReasons = Array.isArray(review.degraded_reasons) ? review.degraded_reasons : [];

  const actualRaw = String(review.ihsg_actual || 'Neutral');
  const pctNum = Number(review.ihsg_actual_pct);
  const hasPct = !isPending && Number.isFinite(pctNum);
  const bpsNum = hasPct ? Math.round(pctNum * 100) : 0;

  let callColor = 'var(--text-primary)';
  let callVariant = 'neutral';
  if (isInsufficient) {
    callColor = 'var(--warning-text)';
    callVariant = 'insufficient';
  } else if (predLower.includes('bull') || predLower.includes('up')) {
    callColor = 'var(--matched-text)';
    callVariant = 'bullish';
  } else if (predLower.includes('bear') || predLower.includes('down')) {
    callColor = 'var(--missed-text)';
    callVariant = 'bearish';
  }

  let verdictColor = 'var(--warning-text)';
  let verdictBg = 'var(--warning-bg)';
  let verdictLabel = 'In Progress';
  let verdictState = 'pending';
  if (isInsufficient && isPending) {
    verdictLabel = 'No Signal';
    verdictState = 'insufficient';
  } else if (!isPending) {
    verdictColor = isMatched ? 'var(--matched-text)' : 'var(--missed-text)';
    verdictBg = isMatched ? 'var(--matched-bg)' : 'var(--missed-bg)';
    verdictLabel = isMatched ? 'Matched' : 'Missed';
    verdictState = isMatched ? 'matched' : 'missed';
  }

  const statedConf = Number(review.ihsg_confidence);
  const hasConf = !isInsufficient && Number.isFinite(statedConf) && statedConf > 0;
  const scoreVal = Number(review.accuracy_score);
  const scorePct = !isPending && Number.isFinite(scoreVal) ? Math.min(100, Math.max(0, Math.round(scoreVal))) : 0;

  const ringR = 32;
  const ringCirc = 2 * Math.PI * ringR;
  const ringOffset = isPending ? ringCirc * 0.72 : ringCirc * (1 - scorePct / 100);

  const closingLevel = review.ihsg_close ?? review.previous_close;
  const hasClosingLevel = closingLevel !== null && closingLevel !== undefined && Number.isFinite(Number(closingLevel));

  const lockStatusRaw = String(review.lock_status || '').toLowerCase();
  const isLockedPreOpen = lockStatusRaw === 'locked_pre_open' || lockStatusRaw === 'locked';
  const lockLabel = isLockedPreOpen ? 'Locked pre-open' : 'Retroactive lock';
  const lockHashShort = review.lock_hash ? String(review.lock_hash).slice(0, 10) : 'hash verified';

  const secEntries = Object.entries(review.sector_accuracy || {});
  const secVerifiable = secEntries.filter(([, hit]) => hit === true || hit === false);
  const secMatched = secVerifiable.filter(([, hit]) => hit === true).length;

  const flowActual = isPending ? 'Session active' : formatFlowLabel(review.foreign_flow_actual);
  const flowColor = flowActual === 'Unverified' ? 'var(--warning-text)' : 'var(--text-primary)';
  const asOfLabel = formatWibTimeLabel(review.as_of_wib || review.created_at);
  const targetSessionLabel = formatHeaderDate(review.target_session_wib || review.date);

  return (
    <section className="stage-card duel-card" aria-label="Forecast versus market close comparison">
      <div className="duel-grid">
        {/* Left Wing: Pre-Open Locked Call */}
        <div className="duel-wing">
          <div className="duel-eyebrow" style={{ flexWrap: 'wrap' }}>
            <span className="duel-dot" style={{ backgroundColor: isInsufficient ? 'var(--warning-text)' : 'var(--accent-brand)' }} aria-hidden="true" />
            <span>{asOfLabel} · Pre-open forecast</span>
            {isDegraded && (
              <span
                className="duel-degraded-chip"
                title={degradedReasons.length > 0 ? `Degraded reasons: ${degradedReasons.join(', ')}` : 'Partial upstream feed degradation'}
              >
                Degraded feed
              </span>
            )}
          </div>

          <div className="duel-call-display" style={{ color: callColor, display: 'inline-flex', alignItems: 'center', gap: '8px' }}>
            <CallDirectionIcon variant={callVariant} />
            <span>{isInsufficient ? 'Insufficient data' : `${predRaw} call`}</span>
          </div>

          <div className="duel-subline tnum">
            {isInsufficient
              ? (degradedReasons.length > 0
                ? `No forecast emitted · ${degradedReasons.join(', ').replaceAll('_', ' ')}`
                : 'Upstream news/market feeds insufficient for a directional call')
              : (
                <>
                  {hasConf ? `Stated ${statedConf}% confidence` : 'Confidence unspecified'}
                  {calibratedConfidencePct != null && Number.isFinite(Number(calibratedConfidencePct)) && (
                    <span style={{ color: 'var(--text-tertiary)' }}>
                      {' '}· Calibrated {Number(calibratedConfidencePct).toFixed(1)}%
                    </span>
                  )}
                </>
              )}
          </div>

          {hasConf && (
            <div className="duel-conf-track" aria-hidden="true">
              <div
                className="duel-conf-fill"
                style={{
                  width: `${Math.min(100, Math.max(4, statedConf))}%`,
                  backgroundColor: callColor,
                }}
              />
            </div>
          )}

          <div className="duel-meta-row">
            <button
              type="button"
              className="duel-lock-btn"
              onClick={onOpenLineage}
              title="Inspect Cryptographic Lock & Data Lineage"
            >
              <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <rect x="3" y="11" width="18" height="11" rx="2" ry="2" />
                <path d="M7 11V7a5 5 0 0 1 10 0v4" />
              </svg>
              <span>{lockLabel}</span>
              <span className="mono" style={{ opacity: 0.82 }}>{lockHashShort}</span>
            </button>
            <span>Exp flow: {formatFlowLabel(review.foreign_flow_predicted)}</span>
          </div>
        </div>

        {/* Center Referee: Score Ring & Verdict */}
        <div className="duel-center">
          <div className="duel-ring-wrap">
            <svg width="78" height="78" viewBox="0 0 78 78" style={{ transform: 'rotate(-90deg)' }} aria-hidden="true">
              <circle cx="39" cy="39" r={ringR} fill="none" stroke="var(--surface-subtle)" strokeWidth="5" />
              <circle
                cx="39"
                cy="39"
                r={ringR}
                fill="none"
                stroke={verdictColor}
                strokeWidth="5"
                strokeDasharray={ringCirc.toFixed(1)}
                strokeDashoffset={ringOffset.toFixed(1)}
                strokeLinecap="round"
              />
            </svg>
            <span className="duel-ring-val tnum">{isPending ? (isInsufficient ? '—' : 'Live') : `${scorePct}%`}</span>
          </div>

          <div className="duel-verdict-pill" style={{ backgroundColor: verdictBg, color: verdictColor }}>
            <VerdictIcon state={verdictState} />
            <span>{verdictLabel}</span>
          </div>

          <div className="duel-date-chip tnum" title={`Target BEI trading session: ${targetSessionLabel}`}>
            {targetSessionLabel}
          </div>
        </div>

        {/* Right Wing: 16:00 IDX Market Close (or Prior Close Reference while session active) */}
        <div className="duel-wing duel-wing-right">
          <div className="duel-eyebrow">
            <span>{isPending ? 'Prior close reference' : '16:00 WIB · Closing auction'}</span>
            <span className="duel-dot" style={{ backgroundColor: isPending ? 'var(--warning-text)' : 'var(--text-tertiary)' }} aria-hidden="true" />
          </div>

          <div className="duel-index-display tnum">
            {hasClosingLevel ? formatNumber(closingLevel) : (isPending ? 'Market open' : 'Unavailable')}
          </div>

          <div
            className="duel-subline tnum"
            style={{
              color: hasPct ? (pctNum >= 0 ? 'var(--matched-text)' : 'var(--missed-text)') : 'var(--text-secondary)',
              fontWeight: 500,
            }}
          >
            {isPending
              ? (review.previous_close_date
                ? `Prior close (${formatHeaderDate(review.previous_close_date)}) · Awaiting 20:00 WIB audit`
                : 'Prior close · Awaiting 20:00 WIB audit')
              : hasPct
                ? `${actualRaw} · ${formatPct(pctNum)} (${bpsNum > 0 ? `+${bpsNum}` : bpsNum} bps)`
                : actualRaw}
          </div>

          <div className="duel-meta-row">
            <span>
              Foreign flow:{' '}
              <strong style={{ color: flowColor, fontWeight: 600 }}>{flowActual}</strong>
            </span>
            <span>·</span>
            <span className="tnum">
              {isPending
                ? `${secEntries.length} sectors tracked`
                : secVerifiable.length > 0
                  ? `${secMatched}/${secVerifiable.length} sectors matched`
                  : 'No scorable sector close'}
            </span>
          </div>
        </div>
      </div>
    </section>
  );
}
