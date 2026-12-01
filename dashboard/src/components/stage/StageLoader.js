'use client';

function EqualizerBars() {
  return (
    <span className="stage-loader-eq" aria-hidden="true">
      <span className="stage-loader-bar bar-1" />
      <span className="stage-loader-bar bar-2" />
      <span className="stage-loader-bar bar-3" />
    </span>
  );
}

export function InlineStageLoader({ label = 'Syncing vault records...' }) {
  return (
    <div className="stage-inline-loader" role="status" aria-live="polite">
      <div className="stage-inline-loader-head">
        <EqualizerBars />
        <span className="stage-inline-loader-label">{label}</span>
      </div>
      <div className="stage-inline-loader-lines" aria-hidden="true">
        <div className="nx-shimmer stage-skel-line w-85" />
        <div className="nx-shimmer stage-skel-line w-65" />
        <div className="nx-shimmer stage-skel-line w-45" />
      </div>
    </div>
  );
}

export default function StageLoader({ label = 'Syncing IDX accountability ledger...' }) {
  return (
    <div className="stage-loader-shell" role="status" aria-live="polite" aria-label={label}>
      {/* Top Masthead Placeholder */}
      <div className="stage-loader-masthead" aria-hidden="true">
        <div className="stage-loader-masthead-inner">
          <div style={{ display: 'flex', alignItems: 'center', gap: '11px' }}>
            <div className="stage-brand-mark">Nx</div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
              <div className="nx-shimmer stage-skel-pill" style={{ width: '68px', height: '14px' }} />
              <div className="nx-shimmer stage-skel-pill" style={{ width: '164px', height: '10px' }} />
            </div>
          </div>
          <div style={{ display: 'flex', gap: '8px' }}>
            <div className="nx-shimmer stage-skel-pill" style={{ width: '104px', height: '32px' }} />
            <div className="nx-shimmer stage-skel-pill" style={{ width: '78px', height: '32px' }} />
            <div className="nx-shimmer stage-skel-pill" style={{ width: '72px', height: '32px' }} />
          </div>
        </div>
      </div>

      {/* Centered Orbital Brand Emblem + Status */}
      <main className="stage-loader-main">
        <div className="stage-loader-beacon">
          <div className="stage-loader-orbit-wrap" aria-hidden="true">
            <div className="stage-loader-orbit-ring" />
            <div className="stage-loader-emblem">Nx</div>
          </div>
          <div className="stage-loader-caption">
            <EqualizerBars />
            <span className="stage-loader-title">{label}</span>
          </div>
          <p className="stage-loader-sub">
            Verifying pre-open locks, IDX closing ticks &amp; hygiene gate
          </p>
        </div>

        {/* Layout-Matched Skeleton Stage */}
        <div className="stage-loader-cards" aria-hidden="true">
          <div className="stage-card stage-loader-scrubber">
            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '14px' }}>
              <div className="nx-shimmer stage-skel-pill" style={{ width: '210px', height: '14px' }} />
              <div className="nx-shimmer stage-skel-pill" style={{ width: '120px', height: '24px' }} />
            </div>
            <div className="nx-shimmer stage-skel-line" style={{ height: '38px', borderRadius: '10px' }} />
          </div>

          <div className="stage-card stage-loader-hero">
            <div className="stage-loader-hero-col">
              <div className="nx-shimmer stage-skel-pill" style={{ width: '140px', height: '12px' }} />
              <div className="nx-shimmer stage-skel-line" style={{ width: '190px', height: '34px', borderRadius: '10px' }} />
              <div className="nx-shimmer stage-skel-pill" style={{ width: '220px', height: '12px' }} />
            </div>
            <div className="stage-loader-hero-mid">
              <div className="nx-shimmer stage-loader-ring-skel" />
              <div className="nx-shimmer stage-skel-pill" style={{ width: '74px', height: '22px' }} />
            </div>
            <div className="stage-loader-hero-col align-end">
              <div className="nx-shimmer stage-skel-pill" style={{ width: '132px', height: '12px' }} />
              <div className="nx-shimmer stage-skel-line" style={{ width: '165px', height: '34px', borderRadius: '10px' }} />
              <div className="nx-shimmer stage-skel-pill" style={{ width: '185px', height: '12px' }} />
            </div>
          </div>

          <div className="stage-card stage-loader-story">
            <div style={{ display: 'flex', gap: '8px', marginBottom: '18px' }}>
              <div className="nx-shimmer stage-skel-pill" style={{ width: '126px', height: '30px' }} />
              <div className="nx-shimmer stage-skel-pill" style={{ width: '132px', height: '30px' }} />
              <div className="nx-shimmer stage-skel-pill" style={{ width: '112px', height: '30px' }} />
            </div>
            <div className="nx-shimmer stage-skel-line w-85" />
            <div className="nx-shimmer stage-skel-line w-92" style={{ marginTop: '10px' }} />
            <div className="nx-shimmer stage-skel-line w-65" style={{ marginTop: '10px' }} />
          </div>
        </div>
      </main>
    </div>
  );
}
