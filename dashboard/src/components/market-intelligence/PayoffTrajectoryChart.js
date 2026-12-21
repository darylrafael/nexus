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

  const xAxisTicks = useMemo(() => {
    const count = trajectoryData.length;
    if (count <= 5) return trajectoryData.map((d) => d.shortDate);
    const idxs = [0, 0.25, 0.5, 0.75, 1].map((f) => Math.round(f * (count - 1)));
    const uniqueIdxs = [...new Set(idxs)];
    return uniqueIdxs.map((idx) => trajectoryData[idx].shortDate);
  }, [trajectoryData]);

  if (trajectoryData.length < 2) {
    return null;
  }

  const width = 760;
  const height = 168;
  const padding = { top: 14, right: 10, bottom: 10, left: 6 };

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
  const yTicks = [yMax, yMin + (yMax - yMin) * 0.66, yMin + (yMax - yMin) * 0.33, yMin];

  const bandWidth = (width - padding.left - padding.right) / Math.max(1, trajectoryData.length - 1);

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
          marginBottom: '12px',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
          <span className="font-mono text-xs font-bold" style={{ color: 'var(--accent-brand)', letterSpacing: '0.04em' }}>
            CUMULATIVE PAYOFF CURVE
          </span>
          <span className="font-mono text-xs" style={{ background: 'var(--surface-well)', color: 'var(--text-secondary)', padding: '3px 8px', borderRadius: '6px' }}>
            {trajectoryData.length} Sessions · 100 bps = 1.00%
          </span>
        </div>

        <div className="chapters-tabs" style={{ maxWidth: '100%' }}>
          <button
            type="button"
            className={`chapter-tab-btn tnum ${selectedStrategy === 'long' ? 'active' : ''}`}
            onClick={() => setSelectedStrategy('long')}
            title={`Realizable Long-Only Headline Payoff: ${fmtBps(longBps)} (${fmtPct(longBps)})`}
          >
            Long-Only ({fmtPct(longBps)})
          </button>
          <button
            type="button"
            className={`chapter-tab-btn tnum ${selectedStrategy === 'combined' ? 'active' : ''}`}
            onClick={() => setSelectedStrategy('combined')}
            title={`Theoretical Combined Long/Short: ${fmtBps(combinedBps)} (${fmtPct(combinedBps)})`}
          >
            Combined L/S · Theoretical ({fmtPct(combinedBps)})
          </button>
          <button
            type="button"
            className={`chapter-tab-btn tnum ${selectedStrategy === 'short' ? 'active' : ''}`}
            onClick={() => setSelectedStrategy('short')}
            title={`Theoretical Short-Only: ${fmtBps(shortBps)} (${fmtPct(shortBps)})`}
          >
            Short · Theoretical ({fmtPct(shortBps)})
          </button>
        </div>
      </div>

      {/* Live readout bar (responsive & never clips off-screen on 390px mobile) */}
      <div
        className="tnum"
        style={{
          minHeight: '36px',
          padding: '7px 12px',
          marginBottom: '8px',
          borderRadius: '10px',
          background: 'var(--surface-subtle)',
          border: '1px solid var(--border-subtle)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: '10px',
          flexWrap: 'wrap',
          fontSize: '12px',
        }}
      >
        {hoveredPoint ? (() => {
          const activeTradeBps = getActiveTradeBps(hoveredPoint);
          return (
            <>
              <span style={{ color: 'var(--text-primary)', fontWeight: 600 }}>
                {hoveredPoint.date} · Call:{' '}
                <span style={{ color: hoveredPoint.pred === 'Bullish' ? 'var(--matched-text)' : hoveredPoint.pred === 'Bearish' ? 'var(--missed-text)' : 'var(--text-secondary)' }}>
                  {hoveredPoint.pred}
                </span>
                {' '}· Actual: {hoveredPoint.actualPct > 0 ? `+${hoveredPoint.actualPct}%` : `${hoveredPoint.actualPct}%`}
              </span>
              <span style={{ color: 'var(--text-secondary)' }}>
                Session:{' '}
                {activeTradeBps === null ? (
                  <strong>0 bps (flat)</strong>
                ) : (
                  <strong style={{ color: activeTradeBps >= 0 ? 'var(--matched-text)' : 'var(--missed-text)' }}>
                    {fmtPct(activeTradeBps)}
                  </strong>
                )}
                {' · '}Cum:{' '}
                <strong style={{ color: hoveredPoint[activeKey] >= 0 ? 'var(--matched-text)' : 'var(--missed-text)' }}>
                  {fmtPct(hoveredPoint[activeKey])} ({fmtBps(hoveredPoint[activeKey])})
                </strong>
              </span>
            </>
          );
        })() : (
          <span style={{ color: 'var(--text-secondary)' }}>
            Hover or tap any column to inspect session payoff · Latest cumulative:{' '}
            <strong style={{ color: latestVal >= 0 ? 'var(--matched-text)' : 'var(--missed-text)' }}>
              {fmtPct(latestVal)} ({fmtBps(latestVal)})
            </strong>
          </span>
        )}
      </div>

      {/* Crisp HTML Y-axis + responsive SVG plot + Crisp HTML X-axis (always >= 11px on 390px mobile) */}
      <div
        role="region"
        aria-label="Interactive performance trajectory chart"
        onMouseLeave={() => setHoveredPoint(null)}
        style={{ display: 'flex', alignItems: 'stretch', gap: '8px', width: '100%' }}
      >
        <div
          className="font-mono tnum"
          aria-hidden="true"
          style={{
            display: 'flex',
            flexDirection: 'column',
            justifyContent: 'space-between',
            padding: '6px 0 24px 0',
            fontSize: '11px',
            color: 'var(--text-secondary)',
            textAlign: 'right',
            minWidth: '46px',
            flexShrink: 0,
            lineHeight: 1,
          }}
        >
          {yTicks.map((tickVal, i) => (
            <span key={i}>{tickVal > 0 ? `+${(tickVal / 100).toFixed(1)}%` : `${(tickVal / 100).toFixed(1)}%`}</span>
          ))}
        </div>

        <div style={{ flex: 1, minWidth: 0 }}>
          <svg
            viewBox={`0 0 ${width} ${height}`}
            style={{ width: '100%', height: 'auto', display: 'block' }}
          >
            <defs>
              <linearGradient id="payoffPositiveGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="var(--matched-text)" stopOpacity="0.32" />
                <stop offset="100%" stopColor="var(--matched-text)" stopOpacity="0.0" />
              </linearGradient>
              <linearGradient id="payoffNegativeGrad" x1="0" y1="1" x2="0" y2="0">
                <stop offset="0%" stopColor="var(--missed-text)" stopOpacity="0.32" />
                <stop offset="100%" stopColor="var(--missed-text)" stopOpacity="0.0" />
              </linearGradient>
            </defs>

            {yTicks.map((tickVal, i) => {
              const yPos = getY(tickVal);
              return (
                <line
                  key={i}
                  x1={padding.left}
                  y1={yPos}
                  x2={width - padding.right}
                  y2={yPos}
                  stroke="var(--border-subtle)"
                  strokeDasharray="3 3"
                  strokeWidth="1"
                />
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

            {hoveredPoint && (() => {
              const activeIdx = trajectoryData.findIndex((pt) => pt.date === hoveredPoint.date);
              if (activeIdx < 0) return null;
              const hx = getX(activeIdx);
              return (
                <line
                  x1={hx}
                  y1={padding.top}
                  x2={hx}
                  y2={height - padding.bottom}
                  stroke="var(--accent-brand)"
                  strokeWidth="1.5"
                  strokeDasharray="3 3"
                  opacity="0.85"
                />
              );
            })()}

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
              const radius = tradeBps === null ? (isHovered ? 5 : 2.5) : isHovered ? 6.5 : 3.5;

              return (
                <circle
                  key={`dot-${d.date}`}
                  cx={cx}
                  cy={cy}
                  r={radius}
                  fill={dotFill}
                  stroke="var(--surface)"
                  strokeWidth="1.5"
                  style={{ transition: 'r 0.14s ease', pointerEvents: 'none' }}
                />
              );
            })}

            {/* Full-height nearest-X crosshair hit bands (hover, tap & keyboard focus) */}
            {trajectoryData.map((d, i) => {
              const cx = getX(i);
              const bandX = Math.max(0, cx - bandWidth / 2);
              return (
                <rect
                  key={`hit-${d.date}`}
                  x={bandX}
                  y={0}
                  width={bandWidth}
                  height={height}
                  fill="transparent"
                  tabIndex={i === 0 || i === trajectoryData.length - 1 ? 0 : -1}
                  role="button"
                  aria-label={`${d.date}: ${fmtPct(d[activeKey])}`}
                  style={{ cursor: 'crosshair', outline: 'none' }}
                  onMouseEnter={() => setHoveredPoint(d)}
                  onClick={() => setHoveredPoint(d)}
                  onFocus={() => setHoveredPoint(d)}
                />
              );
            })}
          </svg>

          <div
            className="font-mono tnum"
            aria-hidden="true"
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginTop: '6px',
              padding: '0 2px',
              fontSize: '11px',
              color: 'var(--text-secondary)',
            }}
          >
            {xAxisTicks.map((lbl) => (
              <span key={lbl}>{lbl}</span>
            ))}
          </div>
        </div>
      </div>

      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          fontSize: '11.5px',
          color: 'var(--text-secondary)',
          marginTop: '10px',
          flexWrap: 'wrap',
          gap: '8px',
        }}
      >
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
            <span style={{ width: '7px', height: '7px', borderRadius: '9999px', background: 'var(--matched-text)', display: 'inline-block' }} aria-hidden="true" />
            Positive trade
          </span>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
            <span style={{ width: '7px', height: '7px', borderRadius: '9999px', background: 'var(--missed-text)', display: 'inline-block' }} aria-hidden="true" />
            Negative trade
          </span>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
            <span style={{ width: '7px', height: '7px', borderRadius: '9999px', background: 'var(--text-tertiary)', display: 'inline-block' }} aria-hidden="true" />
            No position
          </span>
        </span>
        <span>* Gross cash index simulation ex-fees; IDX cash index cannot be directly shorted by retail accounts.</span>
      </div>
    </div>
  );
}
