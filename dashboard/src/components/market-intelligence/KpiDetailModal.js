"use client";

import React, { useEffect } from "react";

function formatPct(val) {
  if (val === null || val === undefined || isNaN(val)) return "0.00%";
  const num = Number(val);
  return `${num > 0 ? "+" : ""}${num.toFixed(2)}%`;
}

function formatHeaderDate(dateStr) {
  if (!dateStr) return "";
  try {
    const [year, month, day] = dateStr.split("-");
    if (!year || !month || !day) return dateStr;
    const months = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];
    const mIdx = parseInt(month, 10) - 1;
    return `${day} ${months[mIdx] || month} ${year}`;
  } catch {
    return dateStr;
  }
}

function getAccuracyTextClass(pctValue) {
  const n = Number(pctValue);
  if (!Number.isFinite(n)) return "text-muted";
  if (n >= 50) return "text-matched";
  if (n >= 40) return "text-warning";
  return "text-missed";
}

function getAccuracyBarColor(pctValue) {
  const n = Number(pctValue);
  if (!Number.isFinite(n)) return "var(--text-tertiary)";
  if (n >= 50) return "var(--matched-text)";
  if (n >= 40) return "var(--warning-text)";
  return "var(--missed-text)";
}

export default function KpiDetailModal({
  isOpen,
  onClose,
  type,
  dashboard,
  data,
  onSelectDate,
  onSwitchView,
}) {
  useEffect(() => {
    const handleKeyDown = (e) => {
      if (e.key === "Escape" && isOpen) {
        onClose();
      }
    };
    if (isOpen) {
      document.body.style.overflow = "hidden";
      window.addEventListener("keydown", handleKeyDown);
    }
    return () => {
      document.body.style.overflow = "";
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [isOpen, onClose]);

  if (!isOpen || !type || !dashboard) return null;

  const nexusStats = data?.nexusStats || data?.stats || {};
  const reviews = dashboard.reviews || [];
  const evaluatedReviews = dashboard.evaluatedReviews || reviews.filter((r) => !r.isPendingReview);

  // Directional metrics
  const bearishSessions = evaluatedReviews.filter((r) => (r.ihsg_predicted || "").toLowerCase().includes("bearish"));
  const bearishHits = bearishSessions.filter((r) => r.ihsg_correct).length;
  const bearishWinRate = bearishSessions.length > 0 ? ((bearishHits / bearishSessions.length) * 100).toFixed(1) : "0.0";

  const bullishSessions = evaluatedReviews.filter((r) => (r.ihsg_predicted || "").toLowerCase().includes("bullish"));
  const bullishHits = bullishSessions.filter((r) => r.ihsg_correct).length;
  const bullishWinRate = bullishSessions.length > 0 ? ((bullishHits / bullishSessions.length) * 100).toFixed(1) : "0.0";

  // Foreign Flow computed stats
  const ffEvaluated = evaluatedReviews.filter((r) => r.foreign_flow_correct !== undefined && r.foreign_flow_correct !== null);
  const ffHits = ffEvaluated.filter((r) => r.foreign_flow_correct).length;
  const ffMatchRate = ffEvaluated.length > 0 ? ((ffHits / ffEvaluated.length) * 100).toFixed(1) : null;

  // Baselines & CI
  const baselines = nexusStats.baselines || {};
  const alwaysBearishPct = baselines.always_bearish_pct ?? data?.stats?.baselines?.always_bearish_pct ?? "—";
  const persistencePct = baselines.persistence_pct ?? data?.stats?.baselines?.persistence_pct ?? "—";
  const ciLower = nexusStats?.direction_ci_95?.lower_pct ?? data?.stats?.directionCi95?.lower_pct ?? "—";
  const ciUpper = nexusStats?.direction_ci_95?.upper_pct ?? data?.stats?.directionCi95?.upper_pct ?? "—";
  const avgStatedConf = nexusStats?.calibration?.average_stated_confidence_pct ?? "—";
  const quarantinedCount = (nexusStats?.rejected_lessons || []).length;

  // Accurate IDX-IC sector mapping across English and Indonesian names
  const sectorMap = {
    "Energy (Oil, Gas & Coal)": { calls: 0, hits: 0, proxies: "Coal, Brent Crude, WTI, Natural Gas" },
    "Basic Materials (Metals & Mining)": { calls: 0, hits: 0, proxies: "LME Nickel, Copper, Gold" },
    "Consumer & Agri (Staples, Discretionary & CPO)": { calls: 0, hits: 0, proxies: "CPO / Palm Oil, Retail Demand" },
    "Financials & Banking": { calls: 0, hits: 0, proxies: "BI Rate, USD/IDR, SBN Yields" },
    "Technology, Telecom & Infra": { calls: 0, hits: 0, proxies: "US 10Y Yield, Data & Toll Infra" },
    "Property & Real Estate": { calls: 0, hits: 0, proxies: "Mortgage Rate, KPR Policy" },
    "Industrials, Health & Logistics": { calls: 0, hits: 0, proxies: "PMI, Freight Rates, Domestic Spending" },
  };

  evaluatedReviews.forEach((r) => {
    const secAcc = r.sector_accuracy || {};
    Object.entries(secAcc).forEach(([secName, hit]) => {
      if (hit !== true && hit !== false) return;
      const lower = secName.toLowerCase();
      let targetCat = null;

      if (lower.includes("energy") || lower.includes("energi") || lower.includes("coal") || lower.includes("batu") || lower.includes("oil") || lower.includes("migas") || lower.includes("gas")) {
        targetCat = "Energy (Oil, Gas & Coal)";
      } else if (lower.includes("basic") || lower.includes("barang baku") || lower.includes("metal") || lower.includes("nickel") || lower.includes("nikel") || lower.includes("mining") || lower.includes("tambang")) {
        targetCat = "Basic Materials (Metals & Mining)";
      } else if (lower.includes("cpo") || lower.includes("consumer") || lower.includes("konsumen") || lower.includes("konsumsi") || lower.includes("agri") || lower.includes("sawit") || lower.includes("staples") || lower.includes("cyclical")) {
        targetCat = "Consumer & Agri (Staples, Discretionary & CPO)";
      } else if (lower.includes("bank") || lower.includes("finan") || lower.includes("keuangan")) {
        targetCat = "Financials & Banking";
      } else if (lower.includes("tech") || lower.includes("teknologi") || lower.includes("infra") || lower.includes("infrastruktur") || lower.includes("telecom") || lower.includes("telekomunikasi")) {
        targetCat = "Technology, Telecom & Infra";
      } else if (lower.includes("properti") || lower.includes("property") || lower.includes("real estate")) {
        targetCat = "Property & Real Estate";
      } else if (lower.includes("industri") || lower.includes("kesehatan") || lower.includes("health") || lower.includes("transport") || lower.includes("logistik")) {
        targetCat = "Industrials, Health & Logistics";
      }

      if (targetCat && sectorMap[targetCat]) {
        sectorMap[targetCat].calls += 1;
        if (hit === true) sectorMap[targetCat].hits += 1;
      }
    });
  });

  // Grounded rules from heuristics metadata (never label Hypothesis as Active Injected)
  const heuristicsList = Array.isArray(nexusStats.heuristics) ? nexusStats.heuristics : [];
  const activeHeuristics = heuristicsList.filter((h) => h?.status === "ACTIVE");
  const sampleRules =
    activeHeuristics.length > 0
      ? activeHeuristics.slice(0, 5)
      : heuristicsList.slice(0, 5).length > 0
        ? heuristicsList.slice(0, 5)
        : (nexusStats.all_lessons || []).slice(0, 5).map((rule, idx) => ({
            id: `rule-${idx + 1}`,
            rule,
            status: "HYPOTHESIS",
          }));

  const winRateNum = Number(dashboard.winRate || 0);
  const hitColorCls = getAccuracyTextClass(winRateNum);
  const brierRaw = nexusStats?.calibration?.brier_score;
  const brierDisplay = brierRaw != null && Number.isFinite(Number(brierRaw)) ? Number(brierRaw).toFixed(4) : "N/A";
  const calConfRaw = nexusStats?.calibration?.calibrated_confidence_pct;

  let title = "";
  let subtitle = "";
  let badgeTag = "";

  if (type === "hit_rate") {
    title = "IHSG Directional Hit Rate";
    subtitle = "Directional Accuracy Breakdown vs Naive Baselines & Confidence Interval";
    badgeTag = "Directional Audit";
  } else if (type === "accuracy") {
    title = "Multi-Factor Composite Accuracy";
    subtitle = "Attribution Weight Decomposition & Calibration Error Model";
    badgeTag = "Scoring Model";
  } else if (type === "sector") {
    title = "Deterministic Sector Engine";
    subtitle = "Commodity Transmission Rules & Sector Win Rate Matrix";
    badgeTag = "Deterministic Logic";
  } else if (type === "memory") {
    title = "Heuristic Memory Feedback Loop";
    subtitle = "Closed-Loop RCA Rules & Pre-Market Prompt Constraints";
    badgeTag = "Artifact Vault";
  }

  return (
    <div className="kpi-modal-overlay" onClick={onClose}>
      <div
        className="kpi-modal-panel"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
      >
        <div className="kpi-modal-header">
          <div>
            <div className="kpi-modal-title-row">
              <h2 className="kpi-modal-title">{title}</h2>
              <span className="kpi-modal-tag font-mono">{badgeTag}</span>
            </div>
            <p className="kpi-modal-subtitle font-mono">{subtitle}</p>
          </div>
          <button
            type="button"
            className="kpi-modal-close-btn"
            onClick={onClose}
            aria-label="Close modal"
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M18 6 6 18" />
              <path d="m6 6 12 12" />
            </svg>
          </button>
        </div>

        <div className="kpi-modal-body">
          {type === "hit_rate" && (
            <div className="kpi-modal-content">
              <div className="kpi-modal-kpi-grid">
                <div className="kpi-modal-card">
                  <div className="modal-metric-label font-mono">REALIZED HIT RATE</div>
                  <div className={`modal-metric-val font-mono ${hitColorCls}`}>{dashboard.winRate}%</div>
                  <div className="modal-metric-sub font-mono">
                    {dashboard.wins} of {dashboard.evaluatedCount} evaluated sessions
                  </div>
                </div>
                <div className="kpi-modal-card">
                  <div className="modal-metric-label font-mono">95% CONFIDENCE INTERVAL</div>
                  <div className="modal-metric-val font-mono">
                    [{ciLower}%, {ciUpper}%]
                  </div>
                  <div className="modal-metric-sub font-mono">Wilson score interval (n = {dashboard.evaluatedCount})</div>
                </div>
                <div className="kpi-modal-card">
                  <div className="modal-metric-label font-mono">ALWAYS-BEARISH BASELINE</div>
                  <div className="modal-metric-val font-mono">{alwaysBearishPct}%</div>
                  <div className="modal-metric-sub font-mono">Passive downtrend benchmark</div>
                </div>
                <div className="kpi-modal-card">
                  <div className="modal-metric-label font-mono">PERSISTENCE BASELINE</div>
                  <div className="modal-metric-val font-mono">{persistencePct}%</div>
                  <div className="modal-metric-sub font-mono">Lag-1 momentum benchmark</div>
                </div>
              </div>

              <div className="kpi-modal-section">
                <div className="modal-section-title font-mono">{"// "}DIRECTIONAL BIAS SPLIT</div>
                <div className="directional-split-grid">
                  <div className="split-box">
                    <div className="split-head">
                      <span className="font-mono text-xs font-semibold text-secondary">
                        ▼ BEARISH CALLS
                      </span>
                      <span className={`font-mono text-xs font-bold ${getAccuracyTextClass(bearishWinRate)}`}>
                        {bearishWinRate}%
                      </span>
                    </div>
                    <div className="split-bar-track">
                      <div
                        className="split-bar-fill"
                        style={{ width: `${bearishWinRate}%`, backgroundColor: getAccuracyBarColor(bearishWinRate) }}
                      />
                    </div>
                    <div className="split-foot font-mono text-xs">
                      {bearishHits} matched of {bearishSessions.length} bearish calls
                    </div>
                  </div>

                  <div className="split-box">
                    <div className="split-head">
                      <span className="font-mono text-xs font-semibold text-secondary">
                        ▲ BULLISH CALLS
                      </span>
                      <span className={`font-mono text-xs font-bold ${getAccuracyTextClass(bullishWinRate)}`}>
                        {bullishWinRate}%
                      </span>
                    </div>
                    <div className="split-bar-track">
                      <div
                        className="split-bar-fill"
                        style={{ width: `${bullishWinRate}%`, backgroundColor: getAccuracyBarColor(bullishWinRate) }}
                      />
                    </div>
                    <div className="split-foot font-mono text-xs">
                      {bullishHits} matched of {bullishSessions.length} bullish calls
                    </div>
                  </div>
                </div>
              </div>

              <div className="institutional-callout">
                <span className="callout-icon font-mono">i</span>
                <div className="callout-text text-xs">
                  <strong>Empirical Assessment:</strong> At {dashboard.winRate}% ({dashboard.wins}/{dashboard.evaluatedCount}), realized directional accuracy currently trails both Always-Bearish ({alwaysBearishPct}%) and Lag-1 Persistence ({persistencePct}%). Bearish accuracy is {bearishWinRate}% vs {bullishWinRate}% on Bullish calls, and sample size remains below statistical significance (n &lt; 30).
                </div>
              </div>

              <div className="kpi-modal-section">
                <div className="modal-section-title font-mono">{"// "}SESSION LOG (CLICK TO INSPECT)</div>
                <div className="modal-sessions-table-wrapper">
                  <table className="modal-table">
                    <thead>
                      <tr>
                        <th>Date</th>
                        <th>Predicted Call</th>
                        <th>Actual Close</th>
                        <th>Outcome</th>
                        <th>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {reviews.map((r) => {
                        const isHit = r.ihsg_correct;
                        const isUp = Number(r.ihsg_actual_pct) >= 0;
                        return (
                          <tr
                            key={r.date}
                            className="clickable-session-row"
                            onClick={() => onSelectDate && onSelectDate(r.date)}
                            title="Click to load this session in main view"
                          >
                            <td className="font-mono font-semibold">{formatHeaderDate(r.date)}</td>
                            <td className="font-mono">{r.ihsg_predicted || "Neutral"}</td>
                            <td className="font-mono">
                              {r.isPendingReview ? (
                                <span className="text-secondary">In Progress</span>
                              ) : (
                                <span className={isUp ? "text-matched" : "text-missed"}>
                                  {formatPct(r.ihsg_actual_pct)}
                                </span>
                              )}
                            </td>
                            <td>
                              {r.isPendingReview ? (
                                <span className="outcome-pill pip-pending">Pending</span>
                              ) : isHit ? (
                                <span className="outcome-pill pip-hit">● Hit</span>
                              ) : (
                                <span className="outcome-pill pip-miss">× Miss</span>
                              )}
                            </td>
                            <td>
                              <span className="table-jump-btn font-mono">View →</span>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {type === "accuracy" && (
            <div className="kpi-modal-content">
              <div className="kpi-modal-kpi-grid">
                <div className="kpi-modal-card">
                  <div className="modal-metric-label font-mono">TRAILING ACCURACY</div>
                  <div className={`modal-metric-val font-mono ${getAccuracyTextClass(dashboard.avgAccuracy)}`}>
                    {dashboard.avgAccuracy}%
                  </div>
                  <div className="modal-metric-sub font-mono">Target threshold: ≥60.0%</div>
                </div>
                <div className="kpi-modal-card">
                  <div className="modal-metric-label font-mono">BRIER ERROR SCORE</div>
                  <div className={`modal-metric-val font-mono ${brierRaw != null && Number(brierRaw) <= 0.25 ? "text-matched" : "text-warning"}`}>
                    {brierDisplay}
                  </div>
                  <div className="modal-metric-sub font-mono">0.00 = perfect · 0.25 = random</div>
                </div>
                <div className="kpi-modal-card">
                  <div className="modal-metric-label font-mono">SHRINKAGE CONFIDENCE</div>
                  <div className="modal-metric-val font-mono">
                    {calConfRaw != null ? `${calConfRaw}%` : "N/A"}
                  </div>
                  <div className="modal-metric-sub font-mono">Calibrated vs Stated ({avgStatedConf}%)</div>
                </div>
                <div className="kpi-modal-card">
                  <div className="modal-metric-label font-mono">EVALUATION SAMPLE</div>
                  <div className="modal-metric-val font-mono">{dashboard.evaluatedCount} Sessions</div>
                  <div className="modal-metric-sub font-mono">Closed-loop 20:00 WIB audit</div>
                </div>
              </div>

              <div className="kpi-modal-section">
                <div className="modal-section-title font-mono">{"// "}3-PILLAR DYNAMIC SCORABLE ATTRIBUTION (50 / 30 / 20)</div>
                <div className="factor-weights-list">
                  <div className="factor-weight-row">
                    <div className="factor-info">
                      <span className="factor-title">1. IHSG Index Direction</span>
                      <span className="factor-desc">Close-to-close directional accuracy against a ±0.20% Neutral threshold band.</span>
                    </div>
                    <div className="factor-stats font-mono">
                      <span className="factor-weight-tag">Weight 50%</span>
                      <span className={`factor-score ${hitColorCls}`}>{dashboard.winRate}% Hit</span>
                    </div>
                  </div>

                  <div className="factor-weight-row">
                    <div className="factor-info">
                      <span className="factor-title">2. Deterministic Sector Breakdown</span>
                      <span className="factor-desc">Rule-mapped sector calls scored strictly against 11 official IDX-IC closing indices.</span>
                    </div>
                    <div className="factor-stats font-mono">
                      <span className="factor-weight-tag">Weight 30%</span>
                      <span className={`factor-score ${getAccuracyTextClass(dashboard.sectorHitRate)}`}>{dashboard.sectorHitRate}% Hit</span>
                    </div>
                  </div>

                  <div className="factor-weight-row">
                    <div className="factor-info">
                      <span className="factor-title">3. Verified Foreign Flow Alignment</span>
                      <span className="factor-desc">D/M/Y date-verified Regular Market accumulation (&gt;+Rp1T) vs distribution (&lt;-Rp1T).</span>
                    </div>
                    <div className="factor-stats font-mono">
                      <span className="factor-weight-tag">Weight 20%</span>
                      <span className="factor-score text-muted">
                        {ffEvaluated.length >= 5 && ffMatchRate ? `${ffMatchRate}% Match` : `n=${ffEvaluated.length} (Unscored <5)`}
                      </span>
                    </div>
                  </div>
                </div>
              </div>

              <div className="institutional-callout">
                <span className="callout-icon font-mono">i</span>
                <div className="callout-text text-xs">
                  <strong>Transparent Normalization:</strong> Composite score ({dashboard.avgAccuracy}%) rescales weights dynamically across verifiable components only. Unverified foreign flow or unverified sector closes remain null rather than penalized or fabricated.
                </div>
              </div>
            </div>
          )}

          {type === "sector" && (
            <div className="kpi-modal-content">
              <div className="kpi-modal-kpi-grid">
                <div className="kpi-modal-card">
                  <div className="modal-metric-label font-mono">AGGREGATE SECTOR ACCURACY</div>
                  <div className={`modal-metric-val font-mono ${getAccuracyTextClass(dashboard.sectorHitRate)}`}>
                    {dashboard.sectorHitRate}%
                  </div>
                  <div className="modal-metric-sub font-mono">
                    {dashboard.totalSectorHits} hits across {dashboard.totalSectorChecks} verifiable calls
                  </div>
                </div>
                <div className="kpi-modal-card">
                  <div className="modal-metric-label font-mono">ENGINE ARCHITECTURE</div>
                  <div className="modal-metric-val font-mono" style={{ fontSize: "16px" }}>
                    Deterministic
                  </div>
                  <div className="modal-metric-sub font-mono">Hardcoded commodity rules</div>
                </div>
                <div className="kpi-modal-card">
                  <div className="modal-metric-label font-mono">TRACKED SECTORS</div>
                  <div className="modal-metric-val font-mono">11 IDX-IC Sectors</div>
                  <div className="modal-metric-sub font-mono">Mapped into 7 analytical groups</div>
                </div>
              </div>

              <div className="kpi-modal-section">
                <div className="modal-section-title font-mono">{"// "}SECTOR PERFORMANCE MATRIX</div>
                <div className="modal-sessions-table-wrapper">
                  <table className="modal-table">
                    <thead>
                      <tr>
                        <th>Sector Category</th>
                        <th>Macro / Commodity Proxy</th>
                        <th>Logged Calls</th>
                        <th>Verified Hits</th>
                        <th>Realized Win Rate</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Object.entries(sectorMap).map(([sectorName, stat]) => {
                        const winPct = stat.calls > 0 ? Math.round((stat.hits / stat.calls) * 100) : 0;
                        return (
                          <tr key={sectorName}>
                            <td className="font-semibold">{sectorName}</td>
                            <td className="font-mono text-xs text-muted">{stat.proxies}</td>
                            <td className="font-mono">{stat.calls > 0 ? stat.calls : "—"}</td>
                            <td className="font-mono">{stat.calls > 0 ? stat.hits : "—"}</td>
                            <td>
                              {stat.calls > 0 ? (
                                <div className="table-acc-bar">
                                  <span className={`font-mono text-xs font-semibold ${getAccuracyTextClass(winPct)}`}>{winPct}%</span>
                                  <div className="acc-track">
                                    <div
                                      className="acc-fill"
                                      style={{ width: `${winPct}%`, backgroundColor: getAccuracyBarColor(winPct) }}
                                    />
                                  </div>
                                </div>
                              ) : (
                                <span className="font-mono text-xs text-muted">Awaiting Sample</span>
                              )}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="kpi-modal-section">
                <div className="modal-section-title font-mono">{"// "}DETERMINISTIC COMMODITY TRANSMISSION RULES</div>
                <div className="causal-rules-grid">
                  <div className="causal-rule-card">
                    <span className="causal-rule-head font-mono">COAL → IDXENERGY</span>
                    <p className="causal-rule-desc">
                      Newcastle thermal coal strength (&gt; +1.0%) maps deterministically to Coal Miners bias (ADRO, PTBA, ITMG, BUMI).
                    </p>
                  </div>
                  <div className="causal-rule-card">
                    <span className="causal-rule-head font-mono">BRENT / WTI → IDXENERGY</span>
                    <p className="causal-rule-desc">
                      Crude oil rallies map positively to upstream producers (MEDC, ENRG, ELSA) while flagging macro fuel subsidy pressure.
                    </p>
                  </div>
                  <div className="causal-rule-card">
                    <span className="causal-rule-head font-mono">LME NICKEL / COPPER → IDXBASIC</span>
                    <p className="causal-rule-desc">
                      Base metal settlement moves transmit directly to Indonesian metals and smelters (INCO, ANTM, NCKL, MDKA).
                    </p>
                  </div>
                  <div className="causal-rule-card">
                    <span className="causal-rule-head font-mono">CPO → IDXNONCYC &amp; AGRI</span>
                    <p className="causal-rule-desc">
                      Palm oil gains support plantation growers (AALI, LSIP, TAPG) while compressing downstream consumer margins (ICBP, INDF).
                    </p>
                  </div>
                </div>
              </div>
            </div>
          )}

          {type === "memory" && (
            <div className="kpi-modal-content">
              <div className="kpi-modal-kpi-grid">
                <div className="kpi-modal-card">
                  <div className="modal-metric-label font-mono">VALIDATED CORPUS</div>
                  <div className="modal-metric-val font-mono">{dashboard.totalLessons} Rules</div>
                  <div className="modal-metric-sub font-mono">{activeHeuristics.length} Active · Passed 5-stage gate</div>
                </div>
                <div className="kpi-modal-card">
                  <div className="modal-metric-label font-mono">QUARANTINED LESSONS</div>
                  <div className="modal-metric-val font-mono text-warning" style={{ fontSize: "18px" }}>
                    {quarantinedCount} Blocked
                  </div>
                  <div className="modal-metric-sub font-mono">Rejected for sign, numeric, or generic errors</div>
                </div>
                <div className="kpi-modal-card">
                  <div className="modal-metric-label font-mono">PROMPT INJECTION CAP</div>
                  <div className="modal-metric-val font-mono text-matched" style={{ fontSize: "15px" }}>
                    Top 5 Ranked Daily
                  </div>
                  <div className="modal-metric-sub font-mono">Selected at 06:55 WIB by decay × regime</div>
                </div>
              </div>

              <div className="kpi-modal-section">
                <div className="modal-section-title font-mono">
                  {"// "}TOP ACTIVE HEURISTIC RULES ({activeHeuristics.length > 0 ? "ACTIVE POOL" : "VALIDATED VAULT"})
                </div>
                <div className="memory-rules-feed">
                  {sampleRules.length > 0 ? (
                    sampleRules.map((item, idx) => {
                      const status = String(item.status || "HYPOTHESIS").toUpperCase();
                      const rateText =
                        item.observed > 0 && item.validation_rate != null
                          ? `${status} · ${Math.round(Number(item.validation_rate))}% (${item.validated}/${item.observed})`
                          : status;
                      return (
                        <div className="memory-rule-card" key={item.id || idx}>
                          <div className="memory-rule-top">
                            <span className="rule-badge font-mono">RULE #{idx + 1}</span>
                            <span
                              className="rule-status font-mono"
                              style={{
                                color: status === "ACTIVE" ? "var(--matched-text)" : "var(--warning-text)",
                              }}
                            >
                              {rateText}
                            </span>
                          </div>
                          <p className="rule-body-text">{String(item.rule || "").replace(/\[|\]/g, "")}</p>
                        </div>
                      );
                    })
                  ) : (
                    <div className="text-secondary font-mono text-xs" style={{ padding: "16px", textAlign: "center" }}>
                      No validated rules recorded in artifact vault yet.
                    </div>
                  )}
                </div>
              </div>

              <div className="memory-modal-action-box">
                <div>
                  <div className="font-semibold text-sm">Full Lessons &amp; Hygiene Audit Database</div>
                  <div className="text-secondary text-xs" style={{ marginTop: "2px" }}>
                    Explore all {dashboard.totalLessons} validated rules, clustered RCA blind spots, and {quarantinedCount} quarantined entries.
                  </div>
                </div>
                <button
                  type="button"
                  className="open-database-btn font-mono"
                  onClick={() => {
                    if (onSwitchView) onSwitchView("lessons");
                  }}
                >
                  Open Lessons Database →
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
