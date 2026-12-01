'use client';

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
  const predRaw = String(review.ihsg_predicted || 'Neutral');
  const predLower = predRaw.toLowerCase();
  const actualRaw = String(review.ihsg_actual || 'Neutral');
  const pctNum = Number(review.ihsg_actual_pct);
  const hasPct = !isPending && Number.isFinite(pctNum);
  const bpsNum = hasPct ? Math.round(pctNum * 100) : 0;

  let callColor = 'var(--text-primary)';
  if (predLower.includes('bull') || predLower.includes('up')) callColor = 'var(--matched-text)';
  else if (predLower.includes('bear') || predLower.includes('down')) callColor = 'var(--missed-text)';

  let verdictColor = 'var(--warning-text)';
  let verdictBg = 'var(--warning-bg)';
  let verdictLabel = 'In Progress';
  if (!isPending) {
    verdictColor = isMatched ? 'var(--matched-text)' : 'var(--missed-text)';
    verdictBg = isMatched ? 'var(--matched-bg)' : 'var(--missed-bg)';
    verdictLabel = isMatched ? 'Matched' : 'Missed';
  }

  const statedConf = Number(review.ihsg_confidence);
  const hasConf = Number.isFinite(statedConf) && statedConf > 0;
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

  return (
    <section className="stage-card duel-card" aria-label="Forecast versus market close comparison">
      <div className="duel-grid">
        {/* Left Wing: 06:55 Pre-Open Locked Call */}
        <div className="duel-wing">
          <div className="duel-eyebrow">
            <span className="duel-dot" style={{ backgroundColor: 'var(--accent-brand)' }} aria-hidden="true" />
            <span>06:55 WIB · Pre-open forecast</span>
          </div>

          <div className="duel-call-display" style={{ color: callColor }}>
            {predRaw} call
          </div>

          <div className="duel-subline tnum">
            {hasConf ? `Stated ${statedConf}% confidence` : 'Confidence unspecified'}
            {calibratedConfidencePct != null && Number.isFinite(Number(calibratedConfidencePct)) && (
              <span style={{ color: 'var(--text-tertiary)' }}>
                {' '}· Calibrated {Number(calibratedConfidencePct).toFixed(1)}%
              </span>
            )}
          </div>

          <div className="duel-conf-track" aria-hidden="true">
            <div
              className="duel-conf-fill"
              style={{
                width: `${hasConf ? Math.min(100, Math.max(4, statedConf)) : 50}%`,
                backgroundColor: callColor,
              }}
            />
          </div>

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
              <span className="mono" style={{ opacity: 0.78 }}>{lockHashShort}</span>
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
            <span className="duel-ring-val tnum">{isPending ? 'Live' : `${scorePct}%`}</span>
          </div>

          <div className="duel-verdict-pill" style={{ backgroundColor: verdictBg, color: verdictColor }}>
            <span className="ledger-status-dot" aria-hidden="true" />
            <span>{verdictLabel}</span>
          </div>

          <div className="duel-date-chip tnum">{formatHeaderDate(review.date)}</div>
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
