"use client";

import React from "react";

function formatCommoditySnippet(item, key) {
  const name = item?.name || key;
  const priceNum = Number(item?.price);
  if (item?.price !== null && item?.price !== undefined && Number.isFinite(priceNum) && priceNum > 0) {
    const isMyr =
      item?.currency === "MYR" ||
      /\b(?:myr|rm)\b/i.test(item?.unit || "") ||
      /\b(?:cpo|palm\s*oil)\b/i.test(name);
    if (isMyr) {
      return `${name}: RM ${priceNum.toLocaleString("en-US", { maximumFractionDigits: 2 })}`;
    }
    return `${name}: $${priceNum.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  }
  if (item?.change_pct !== null && item?.change_pct !== undefined && Number.isFinite(Number(item.change_pct))) {
    const chg = Number(item.change_pct);
    return `${name}: ${chg >= 0 ? "+" : ""}${chg.toFixed(2)}%`;
  }
  return `${name}: ${item?.signal || "Unavailable"}`;
}

function getFlagPalette(flag) {
  if (flag === "VALID" || flag === "LOCKED PRE-OPEN") {
    return {
      bg: "var(--matched-bg)",
      color: "var(--matched-text)",
      border: "var(--matched-border)",
    };
  }
  if (flag === "INVALID" || flag === "FAILED") {
    return {
      bg: "var(--missed-bg)",
      color: "var(--missed-text)",
      border: "var(--missed-border)",
    };
  }
  return {
    bg: "var(--warning-bg)",
    color: "var(--warning-text)",
    border: "var(--warning-border)",
  };
}

export default function DataLineageView({ review: reviewProp, activeReview }) {
  const review = reviewProp || activeReview;
  if (!review) {
    return (
      <div style={{ padding: "20px", color: "var(--text-secondary)", fontFamily: "var(--font-mono)", fontSize: "12px" }}>
        No session selected. Please select a trading session to view quantitative data lineage.
      </div>
    );
  }

  const dq = review.data_quality || {};
  const dqChecks = dq.checks || {};

  // Flow validity must respect audit rejections, missing/Unknown actuals, flow_verified boolean, and date matching
  const flowVal = review.foreign_flow_actual;
  const flowKnown = Boolean(flowVal && flowVal !== "Unknown" && flowVal !== "Not reviewed");
  const rawFlowMatch = dq.flow_date_matched !== undefined ? dq.flow_date_matched : dqChecks.flow_date_matched;
  const hasRejectionReason = Boolean(dq.flow_reason && dq.flow_reason !== "classified_successfully");
  let flowValidity = "UNVERIFIED";
  if (review.foreign_flow_audit_note || !flowKnown || dq.flow_verified === false || hasRejectionReason) {
    flowValidity = "UNVERIFIED";
  } else if (dq.flow_verified === true) {
    flowValidity = "VALID";
  } else if (typeof rawFlowMatch === "string") {
    flowValidity =
      rawFlowMatch.includes("matched=") && !rawFlowMatch.includes("matched=none") && !rawFlowMatch.includes("matched=mismatch")
        ? "VALID"
        : "UNVERIFIED";
  } else if (rawFlowMatch === true) {
    flowValidity = "VALID";
  }

  const usdidrVal = review.actual_usdidr || review.macro?.usdidr_rate;
  const usdidrDisplay =
    usdidrVal && Number.isFinite(Number(usdidrVal)) && Number(usdidrVal) > 0
      ? `Rp ${Number(usdidrVal).toLocaleString("en-US")}`
      : usdidrVal && usdidrVal !== "Illustrative"
        ? String(usdidrVal)
        : "Unavailable";

  const flowDisplay = flowKnown ? flowVal : "Unverified";

  const comEntries = Object.entries(review.actual_commodities || {});
  const commodityDisplay =
    comEntries.length > 0
      ? comEntries
          .slice(0, 3)
          .map(([k, v]) => formatCommoditySnippet(v, k))
          .join(" · ")
      : "No commodity feeds logged for this session";

  const lockStatus = String(review.lock_status || "untracked").toLowerCase();
  const isPreOpenLock = lockStatus === "locked_pre_open";
  const lockBadgeLabel = isPreOpenLock
    ? "LOCKED PRE-OPEN"
    : lockStatus === "retroactive"
      ? "RETROACTIVE"
      : lockStatus === "locked_post_open"
        ? "POST-OPEN LOCK"
        : "UNVERIFIED";
  const lockColors = getFlagPalette(lockBadgeLabel);

  const sectorCount = review.sector_accuracy ? Object.keys(review.sector_accuracy).length : 0;
  const scorableSectors = Object.values(review.sector_accuracy || {}).filter((v) => v === true || v === false).length;

  const ihsgValidity =
    dq.ohlc_valid === false
      ? "INVALID"
      : review.ihsg_actual
        ? "VALID"
        : "PENDING";

  const fxValidity =
    review.usdidr_change_source === "consecutive_spot_close" && usdidrDisplay !== "Unavailable"
      ? "VALID"
      : dq.fx_consistent === false || dq.fx_reliable === false
        ? "INVALID"
        : usdidrDisplay !== "Unavailable"
          ? "VALID"
          : "UNAVAILABLE";

  const sectorValidity =
    dq.sector_data_is_close === false
      ? "INVALID"
      : scorableSectors > 0
        ? "VALID"
        : review.isPendingReview
          ? "PENDING"
          : "UNAVAILABLE";

  const lineageItems = [
    {
      metric: "IHSG Index Close (^JKSE)",
      value: review.ihsg_actual
        ? `${review.ihsg_actual.toUpperCase()} (${review.ihsg_actual_pct > 0 ? "+" : ""}${Number(review.ihsg_actual_pct || 0).toFixed(2)}%)`
        : "Pending Close",
      source: review.ihsg_source || "Yahoo Finance (^JKSE)",
      date: review.date,
      retrievalTime: review.isPendingReview ? "Pending 20:00 WIB" : "20:00 WIB",
      validityFlag: ihsgValidity,
      note:
        dq.ohlc_valid === false
          ? "Stored OHLC candle check failed validation (Close/High/Low geometry or stale repeated close detected during rescore)."
          : "Validated against strict OHLC checks: Close <= High, Close >= Low, distinct from previous candle.",
    },
    {
      metric: "USD/IDR Exchange Rate (USDIDR=X)",
      value: usdidrDisplay,
      source: "Yahoo Finance (USDIDR=X)",
      date: review.date,
      retrievalTime: review.isPendingReview ? "Prev Close Ref" : "20:00 WIB",
      validityFlag: fxValidity,
      note:
        review.usdidr_change_source === "consecutive_spot_close"
          ? "Closing spot rate verified; stored single-candle daily % anomaly was normalized against consecutive spot closes."
          : "Cross-checked against consecutive spot closes; prevents multi-day FX deltas from distorting daily attribution.",
    },
    {
      metric: "Foreign Net Flow (Regular Market)",
      value: flowDisplay,
      source: "IDX Regular Market News (Tavily Verified)",
      date: review.date,
      retrievalTime: review.isPendingReview ? "Pending 20:00 WIB" : "20:00 WIB",
      validityFlag: flowValidity,
      note: review.foreign_flow_audit_note
        ? review.foreign_flow_audit_note
        : hasRejectionReason
          ? `Verification check returned '${dq.flow_reason}'; metric kept as Unverified and excluded from scoring denominator.`
          : dq.flow_verified === true && flowKnown
            ? "Verified closing BEI regular-market foreign flow with strict Indonesian D/M/Y date matching."
            : typeof rawFlowMatch === "string"
              ? `Calendar check (${rawFlowMatch}). Strict Indonesian D/M/Y calendar matching enforced.`
              : "Strict Indonesian D/M/Y date verification on Regular Market flow; unverified reports are excluded rather than guessed.",
    },
    {
      metric: "Sector Breakdown (11 IDX-IC Indices)",
      value: sectorCount > 0 ? `${scorableSectors}/${sectorCount} Scorable` : "Pending Attribution",
      source: "IDX-IC Sector Indices via IDX Web Feeds",
      date: review.date,
      retrievalTime: review.isPendingReview ? "Pending 20:00 WIB" : "20:00 WIB",
      validityFlag: sectorValidity,
      note: "Closing data strictly enforced; midday Sesi I snapshots are rejected.",
    },
    {
      metric: "Commodity Proxies (Energy, Metals, Ag)",
      value: commodityDisplay,
      source: "Yahoo Finance Futures & Cash Web Search",
      date: review.date,
      retrievalTime: "Pre-Market / Close",
      validityFlag: comEntries.length > 0 ? "VALID" : "UNAVAILABLE",
      note: "Direct exchange futures shown in USD; regional cash benchmarks without structured APIs marked unavailable when unverified.",
    },
  ];

  return (
    <div className="data-lineage-view" style={{ display: "flex", flexDirection: "column", gap: "18px" }}>
      {/* Cryptographic Lock Verification Card */}
      <div
        style={{
          background: "var(--surface)",
          border: `1px solid ${lockColors.border}`,
          padding: "16px",
          borderRadius: "var(--radius-sm)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px", marginBottom: "8px" }}>
          <span className="font-mono text-xs font-bold" style={{ color: "var(--accent-cyan)" }}>
            CRYPTOGRAPHIC PREDICTION LOCK · SESSION {review.date}
          </span>
          <span
            className="font-mono text-xs font-bold"
            style={{
              padding: "3px 8px",
              borderRadius: "4px",
              background: lockColors.bg,
              color: lockColors.color,
              border: `1px solid ${lockColors.border}`,
            }}
          >
            {lockBadgeLabel}
          </span>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: "8px", fontSize: "12px", fontFamily: "var(--font-mono)", marginBottom: "8px" }}>
          <div>
            SHA-256 Lock: <strong className="text-primary">{review.lock_hash || "None"}</strong>
          </div>
          <div>
            Locked At: <strong className="text-primary">{review.locked_at || "Not Pre-Open"}</strong>
          </div>
          <div>
            Hash Computed: <strong className="text-primary">{review.hash_computed_at || "—"}</strong>
          </div>
        </div>

        <div style={{ fontSize: "12px", color: "var(--text-secondary)", lineHeight: 1.45 }}>
          {review.lock_note ||
            (isPreOpenLock
              ? "Morning forecast hash anchored before 09:00 WIB IDX opening bell."
              : "Historical session without verifiable pre-open ledger proof prior to 09:00 WIB.")}
        </div>
      </div>

      {/* Lineage Breakdown */}
      <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
        {lineageItems.map((item, idx) => {
          const badge = getFlagPalette(item.validityFlag);
          return (
            <div
              key={idx}
              style={{
                background: "var(--surface)",
                border: "1px solid var(--border-default)",
                borderRadius: "var(--radius-sm)",
                padding: "14px",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: "8px", marginBottom: "6px" }}>
                <div>
                  <div style={{ fontSize: "13px", fontWeight: 700, color: "var(--text-primary)" }}>
                    {item.metric}
                  </div>
                  <div className="font-mono text-xs" style={{ color: "var(--accent-cyan)", marginTop: "2px" }}>
                    Source: {item.source}
                  </div>
                </div>
                <span
                  className="font-mono text-xs font-bold"
                  style={{
                    padding: "3px 8px",
                    borderRadius: "4px",
                    background: badge.bg,
                    color: badge.color,
                    border: `1px solid ${badge.border}`,
                  }}
                >
                  {item.validityFlag}
                </span>
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: "8px", margin: "8px 0", fontSize: "12px", fontFamily: "var(--font-mono)" }}>
                <div>Recorded Value: <strong className="text-primary">{item.value}</strong></div>
                <div>Snapshot Date: <strong>{item.date}</strong></div>
                <div>Retrieval Window: <strong>{item.retrievalTime}</strong></div>
              </div>

              <div style={{ fontSize: "12px", color: "var(--text-tertiary)", borderTop: "1px solid var(--border-subtle)", paddingTop: "6px", marginTop: "6px" }}>
                {item.note}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
