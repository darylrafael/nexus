'use client';

import { useMemo, useState } from 'react';

export default function PayoffTrajectoryChart({ reviews = [], payoffStats = {} }) {
  const [selectedStrategy, setSelectedStrategy] = useState('long'); // 'long' | 'combined' | 'short'
  const [hoveredPoint, setHoveredPoint] = useState(null);

  const trajectoryData = useMemo(() => {
    const chronological = [...reviews]
      .filter((r) => !r.isPendingReview && r.ihsg_actual_pct !== null && r.ihsg_actual_pct !== undefined)
      .sort((a, b) => a.date.localeCompare(b.date));

    let cumLong = 0;
    let cumShort = 0;
    let cumCombined = 0;
    const points = [];

    for (let idx = 0; idx < chronological.length; idx++) {
      const r = chronological[idx];
      const returnPct = Number(r.ihsg_actual_pct) || 0;
      const returnBps = Math.round(returnPct * 100);
      const pred = (r.ihsg_predicted || '').toLowerCase();

      let tradeType = 'none';
      let dailyBps = 0;

      if (pred.includes('bullish') || pred.includes('up')) {
        tradeType = 'long';
        dailyBps = returnBps;
        cumLong += dailyBps;
        cumCombined += dailyBps;
      } else if (pred.includes('bearish') || pred.includes('down')) {
        tradeType = 'short';
        dailyBps = -returnBps;
        cumShort += dailyBps;
        cumCombined += dailyBps;
      }

      points.push({
        date: r.date,
        shortDate: r.date.slice(5),
        tradeType,
        pred: r.ihsg_predicted,
        actual: r.ihsg_actual,
        actualPct: returnPct,
        dailyBps,
        longBps: tradeType === 'long' ? dailyBps : 0,
        shortBps: tradeType === 'short' ? dailyBps : 0,
        cumLong,
        cumShort,
        cumCombined,
        correct: r.ihsg_correct,
        stepIndex: idx + 1,
      });
    }

    return points;
  }, [reviews]);

  if (trajectoryData.length < 2) {
    return null;
  }

  const width = 760;
  const height = 180;
  const padding = { top: 18, right: 24, bottom: 30, left: 54 };

  const activeKey =
    selectedStrategy === 'combined'
      ? 'cumCombined'
      : selectedStrategy === 'short'
        ? 'cumShort'
        : 'cumLong';

  const values = trajectoryData.map((d) => d[activeKey]);
  const minVal = Math.min(0, ...values);
  const maxVal = Math.max(0, ...values);
  const range = maxVal - minVal || 100;
  const yPadding = range * 0.14;
  const yMin = minVal - yPadding;
  const yMax = maxVal + yPadding;

  const getX = (index) =>
    padding.left + (index / (trajectoryData.length - 1)) * (width - padding.left - padding.right);

  const getY = (val) =>
    height - padding.bottom - ((val - yMin) / (yMax - yMin)) * (height - padding.top - padding.bottom);

  const zeroY = getY(0);

  const pointsString = trajectoryData
    .map((d, i) => `${getX(i).toFixed(1)},${getY(d[activeKey]).toFixed(1)}`)
    .join(' ');

  const areaString = `${getX(0).toFixed(1)},${zeroY.toFixed(1)} ${pointsString} ${getX(trajectoryData.length - 1).toFixed(1)},${zeroY.toFixed(1)}`;

  const latestVal = values[values.length - 1] || 0;
  const isPositive = latestVal >= 0;
  const yTicks = [yMin, yMin + (yMax - yMin) * 0.33, yMin + (yMax - yMin) * 0.66, yMax];

  const lastPt = trajectoryData[trajectoryData.length - 1] || {};
  const combinedBps = Number(payoffStats?.long_short_total_bps ?? lastPt.cumCombined ?? 0);
  const shortBps = Number(payoffStats?.short_only_total_bps ?? lastPt.cumShort ?? 0);
  const longBps = Number(payoffStats?.long_only_total_bps ?? lastPt.cumLong ?? 0);
  const fmtPct = (bps) => `${bps >= 0 ? '+' : ''}${(bps / 100).toFixed(2)}%`;
  const fmtBps = (bps) => `${bps >= 0 ? '+' : ''}${bps} bps`;

  const getActiveTradeBps = (pt) => {
    if (selectedStrategy === 'long') return pt.tradeType === 'long' ? pt.longBps : null;
    if (selectedStrategy === 'short') return pt.tradeType === 'short' ? pt.shortBps : null;
    return pt.tradeType === 'none' ? null : pt.dailyBps;
  };

  return (
    <div className="payoff-trajectory-module" style={{ padding: '8px 0 0' }}>
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '8px',
          marginBottom: '10px',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
          <span className="font-mono text-xs font-bold" style={{ color: 'var(--accent-cyan)', letterSpacing: '0.04em' }}>
            CUMULATIVE PAYOFF CURVE
          </span>
          <span className="font-mono text-xs" style={{ background: 'var(--surface-well)', padding: '2px 6px', borderRadius: '3px' }}>
            {trajectoryData.length} Sessions · 100 bps = 1.00%
          </span>
        </div>

        <div className="filter-tabs" style={{ flexWrap: 'wrap' }}>
          <button
            type="button"
            className={`filter-tab-btn font-mono text-xs ${selectedStrategy === 'long' ? 'active' : ''}`}
            onClick={() => setSelectedStrategy('long')}
            title={`Realizable Long-Only Headline Payoff: ${fmtBps(longBps)} (${fmtPct(longBps)})`}
          >
            Long-Only ({fmtPct(longBps)})
          </button>
          <button
            type="button"
            className={`filter-tab-btn font-mono text-xs ${selectedStrategy === 'combined' ? 'active' : ''}`}
            onClick={() => setSelectedStrategy('combined')}
            title={`Theoretical Combined Long/Short: ${fmtBps(combinedBps)} (${fmtPct(combinedBps)})`}
          >
            Combined L/S · Theoretical ({fmtPct(combinedBps)})
          </button>
          <button
            type="button"
            className={`filter-tab-btn font-mono text-xs ${selectedStrategy === 'short' ? 'active' : ''}`}
            onClick={() => setSelectedStrategy('short')}
            title={`Theoretical Short-Only: ${fmtBps(shortBps)} (${fmtPct(shortBps)})`}
          >
            Short · Theoretical ({fmtPct(shortBps)})
          </button>
        </div>
      </div>

      <div
        tabIndex={0}
        role="region"
        aria-label="Interactive performance trajectory chart"
        style={{ position: 'relative', width: '100%' }}
      >
        <svg
          viewBox={`0 0 ${width} ${height}`}
          style={{ width: '100%', height: 'auto', display: 'block', overflow: 'visible' }}
        >
          <defs>
            <linearGradient id="payoffPositiveGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="var(--matched-text)" stopOpacity="0.35" />
              <stop offset="100%" stopColor="var(--matched-text)" stopOpacity="0.0" />
            </linearGradient>
            <linearGradient id="payoffNegativeGrad" x1="0" y1="1" x2="0" y2="0">
              <stop offset="0%" stopColor="var(--missed-text)" stopOpacity="0.35" />
              <stop offset="100%" stopColor="var(--missed-text)" stopOpacity="0.0" />
            </linearGradient>
          </defs>

          {yTicks.map((tickVal, i) => {
            const yPos = getY(tickVal);
            return (
              <g key={i}>
                <line
                  x1={padding.left}
                  y1={yPos}
                  x2={width - padding.right}
                  y2={yPos}
                  stroke="var(--border-subtle)"
                  strokeDasharray="3 3"
                  strokeWidth="1"
                />
                <text
                  x={padding.left - 8}
                  y={yPos + 4}
                  fill="var(--text-tertiary)"
                  fontSize="11"
                  fontFamily="var(--font-mono)"
                  textAnchor="end"
                >
                  {tickVal > 0 ? `+${(tickVal / 100).toFixed(1)}%` : `${(tickVal / 100).toFixed(1)}%`}
                </text>
              </g>
            );
          })}

          <line
            x1={padding.left}
            y1={zeroY}
            x2={width - padding.right}
            y2={zeroY}
            stroke="var(--border-strong)"
            strokeWidth="1.5"
            strokeDasharray="4 2"
          />

          <polygon
            points={areaString}
            fill={isPositive ? 'url(#payoffPositiveGrad)' : 'url(#payoffNegativeGrad)'}
          />

          <polyline
            fill="none"
            stroke={isPositive ? 'var(--matched-text)' : 'var(--missed-text)'}
            strokeWidth="2.5"
            strokeLinecap="round"
            strokeLinejoin="round"
            points={pointsString}
          />

          {trajectoryData.map((d, i) => {
            const cx = getX(i);
            const cy = getY(d[activeKey]);
            const isHovered = hoveredPoint?.date === d.date;
            const tradeBps = getActiveTradeBps(d);
            const dotFill =
              tradeBps === null
                ? 'var(--text-tertiary)'
                : tradeBps >= 0
                  ? 'var(--matched-text)'
                  : 'var(--missed-text)';
            const radius = tradeBps === null ? (isHovered ? 4.5 : 2.5) : isHovered ? 6 : 3.5;

            return (
              <g
                key={d.date}
                onMouseEnter={() => setHoveredPoint(d)}
                onMouseLeave={() => setHoveredPoint(null)}
              >
                <circle
                  cx={cx}
                  cy={cy}
                  r={radius}
                  fill={dotFill}
                  stroke="var(--surface)"
                  strokeWidth="1.5"
                  style={{ transition: 'r 0.15s ease' }}
                />
                {(i % 4 === 0 || i === trajectoryData.length - 1) && (
                  <text
                    x={cx}
                    y={height - 10}
                    fill="var(--text-tertiary)"
                    fontSize="11"
                    fontFamily="var(--font-mono)"
                    textAnchor="middle"
                  >
                    {d.shortDate}
                  </text>
                )}
              </g>
            );
          })}
        </svg>

        {hoveredPoint && (() => {
          const activeTradeBps = getActiveTradeBps(hoveredPoint);
          return (
            <div
              style={{
                position: 'absolute',
                top: '8px',
                right: '12px',
                background: 'var(--surface-well)',
                border: '1px solid var(--border-strong)',
                borderRadius: '6px',
                padding: '8px 12px',
                fontSize: '11.5px',
                fontFamily: 'var(--font-mono)',
                boxShadow: 'var(--shadow-raised)',
                pointerEvents: 'none',
                zIndex: 20,
              }}
            >
              <div style={{ fontWeight: 700, color: 'var(--text-primary)', marginBottom: '3px' }}>
                Session: {hoveredPoint.date}
              </div>
              <div>
                Call:{' '}
                <strong style={{ color: hoveredPoint.pred === 'Bullish' ? 'var(--matched-text)' : hoveredPoint.pred === 'Bearish' ? 'var(--missed-text)' : 'var(--text-secondary)' }}>
                  {hoveredPoint.pred}
                </strong>
                {' · '}Actual:{' '}
                <strong>{hoveredPoint.actualPct > 0 ? `+${hoveredPoint.actualPct}%` : `${hoveredPoint.actualPct}%`}</strong>
              </div>
              <div>
                Session Payoff:{' '}
                {activeTradeBps === null ? (
                  <strong className="text-muted">No active {selectedStrategy} position (0 bps)</strong>
                ) : (
                  <strong style={{ color: activeTradeBps >= 0 ? 'var(--matched-text)' : 'var(--missed-text)' }}>
                    {fmtPct(activeTradeBps)} ({fmtBps(activeTradeBps)})
                  </strong>
                )}
              </div>
              <div style={{ borderTop: '1px solid var(--border-subtle)', marginTop: '4px', paddingTop: '4px' }}>
                Cumulative:{' '}
                <strong style={{ color: hoveredPoint[activeKey] >= 0 ? 'var(--matched-text)' : 'var(--missed-text)' }}>
                  {fmtPct(hoveredPoint[activeKey])} ({fmtBps(hoveredPoint[activeKey])})
                </strong>
              </div>
            </div>
          );
        })()}
      </div>

      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          fontSize: '11px',
          color: 'var(--text-tertiary)',
          marginTop: '8px',
          flexWrap: 'wrap',
          gap: '6px',
        }}
      >
        <span>
          ● Positive trade · ● Negative trade · ● No position · <strong>100 bps = 1.00%</strong>
        </span>
        <span>* Gross cash index simulation ex-fees; IDX cash index cannot be directly shorted by retail accounts.</span>
      </div>
    </div>
  );
}
