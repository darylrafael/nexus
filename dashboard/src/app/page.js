"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import LessonsDatabaseView from "../components/views/LessonsDatabaseView";
import ExecutionTelemetryView from "../components/views/ExecutionTelemetryView";
import SideSheet from "../components/common/SideSheet";
import MethodologyView from "../components/common/MethodologyView";
import DataLineageView from "../components/common/DataLineageView";
import PipelineStatusView from "../components/common/PipelineStatusView";
import PayoffTrajectoryChart from "../components/market-intelligence/PayoffTrajectoryChart";
import BenchmarkComparisonBars from "../components/market-intelligence/BenchmarkComparisonBars";
import ConfidenceCalibrationVisual from "../components/market-intelligence/ConfidenceCalibrationVisual";
import KpiDetailModal from "../components/market-intelligence/KpiDetailModal";
import SessionScrubber from "../components/stage/SessionScrubber";
import ConfrontationHero from "../components/stage/ConfrontationHero";
import CommandPalette from "../components/stage/CommandPalette";
import StageLoader, { InlineStageLoader } from "../components/stage/StageLoader";

const formatPct = (value) => {
  const num = Number(value);
  if (!Number.isFinite(num)) return "0.0%";
  return `${num > 0 ? "+" : ""}${num.toFixed(2)}%`;
};

const formatNumber = (value) => {
  const num = Number(value);
  if (!Number.isFinite(num)) return "N/A";
  return new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 }).format(num);
};

const formatCommodityPrice = (item) => {
  const num = Number(item?.price);
  if (!Number.isFinite(num) || num <= 0) return null;
  const isMyr =
    item?.currency === "MYR" ||
    /\b(?:myr|rm)\b/i.test(item?.unit || "") ||
    /\b(?:cpo|palm\s*oil)\b/i.test(item?.name || "");
  if (isMyr) {
    return `RM ${new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 }).format(num)}`;
  }
  return `$${new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(num)}`;
};

const formatHeaderDate = (dateStr) => {
  if (!dateStr) return "";
  try {
    const [year, month, day] = dateStr.split("-");
    if (!year || !month || !day) return dateStr;
    const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    const mIdx = parseInt(month, 10) - 1;
    return `${day} ${months[mIdx] || month} ${year}`;
  } catch (e) {
    return dateStr;
  }
};

const cleanNarrative = (str) => {
  if (!str || typeof str !== "string") return "";
  return str
    .replace(/\[([^\]]+)\]/g, "$1")
    .replace(/^Illustrative lesson:\s*/i, "")
    .replace(/^Illustrative:\s*/i, "")
    .replace(/^Demo fixture:\s*/i, "")
    .replace(/\billustrative\b\s*/gi, "")
    .replace(/\s{2,}/g, " ")
    .trim();
};

const formatFlowLabel = (raw) => {
  if (!raw || raw === "Unknown" || raw === "N/A") return "Unverified";
  return String(raw).replace("/", " / ");
};

const getIdxMarketStatus = (holidays = {}) => {
  try {
    const now = new Date();
    const todayKey = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Jakarta" }).format(now);
    if (holidays && typeof holidays === "object" && holidays[todayKey]) {
      return {
        isOpen: false,
        status: "closed",
        label: "IDX Closed (Holiday)",
        detail: String(holidays[todayKey]),
      };
    }

    const wibStr = now.toLocaleString("en-US", { timeZone: "Asia/Jakarta" });
    const wib = new Date(wibStr);
    const day = wib.getDay();
    const hour = wib.getHours();
    const min = wib.getMinutes();
    const totalMin = hour * 60 + min;

    if (day === 0 || day === 6) {
      return { isOpen: false, status: "closed", label: "IDX Closed (Weekend)" };
    }

    if (day >= 1 && day <= 4) {
      if (totalMin >= 540 && totalMin < 720) {
        return { isOpen: true, status: "open", label: "IDX Open · Session 1" };
      }
      if (totalMin >= 720 && totalMin < 810) {
        return { isOpen: false, status: "recess", label: "IDX Midday Break" };
      }
      if (totalMin >= 810 && totalMin < 960) {
        return { isOpen: true, status: "open", label: "IDX Open · Session 2" };
      }
      return { isOpen: false, status: "closed", label: "IDX Closed" };
    }

    if (day === 5) {
      if (totalMin >= 540 && totalMin < 690) {
        return { isOpen: true, status: "open", label: "IDX Open · Session 1" };
      }
      if (totalMin >= 690 && totalMin < 840) {
        return { isOpen: false, status: "recess", label: "IDX Midday Break" };
      }
      if (totalMin >= 840 && totalMin < 960) {
        return { isOpen: true, status: "open", label: "IDX Open · Session 2" };
      }
      return { isOpen: false, status: "closed", label: "IDX Closed" };
    }

    return { isOpen: false, status: "closed", label: "IDX Closed" };
  } catch (e) {
    return { isOpen: false, status: "closed", label: "IDX Closed" };
  }
};

const KNOWN_OUTLETS = {
  "idxchannel.com": "IDX Channel",
  "kontan.co.id": "Kontan",
  "cnbcindonesia.com": "CNBC Indonesia",
  "bisnis.com": "Bisnis.com",
  "bloomberg.com": "Bloomberg",
  "reuters.com": "Reuters",
  "investing.com": "Investing.com",
  "tradingeconomics.com": "TradingEconomics",
  "antaranews.com": "Antara",
  "detik.com": "Detik Finance",
  "kompas.com": "Kompas",
  "barchart.com": "Barchart",
  "marketwatch.com": "MarketWatch",
  "yahoo.com": "Yahoo Finance",
};

function formatSourceLabel(url) {
  if (!url) return "Source";
  try {
    const host = new URL(url).hostname.replace(/^www\./, "").toLowerCase();
    for (const [domain, name] of Object.entries(KNOWN_OUTLETS)) {
      if (host.includes(domain)) return name;
    }
    const cleanHost = host.split(".")[0];
    return cleanHost.charAt(0).toUpperCase() + cleanHost.slice(1);
  } catch (e) {
    return "Source";
  }
}

function sanitizeHttpUrl(rawUrl) {
  if (!rawUrl || typeof rawUrl !== "string") return null;
  try {
    const parsed = new URL(rawUrl.trim());
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return parsed.href;
    }
    return null;
  } catch {
    return null;
  }
}

function SignalIcon({ variant, size = 11 }) {
  if (variant === "up") {
    return (
      <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M7 17 17 7" />
        <path d="M8 7h9v9" />
      </svg>
    );
  }
  if (variant === "down") {
    return (
      <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M7 7 17 17" />
        <path d="M17 8v9H8" />
      </svg>
    );
  }
  if (variant === "matched") {
    return (
      <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <polyline points="20 6 9 17 4 12" />
      </svg>
    );
  }
  if (variant === "missed") {
    return (
      <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M18 6 6 18" />
        <path d="m6 6 12 12" />
      </svg>
    );
  }
  if (variant === "pending") {
    return (
      <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <circle cx="12" cy="12" r="10" />
        <polyline points="12 6 12 12 16 14" />
      </svg>
    );
  }
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <line x1="5" y1="12" x2="19" y2="12" />
    </svg>
  );
}

function RenderWithSources({ text, sources = {} }) {
  if (!text || typeof text !== "string") return null;

  const citationRegex = /(\s*)([\(\[]?\s*(?:Source(?:\s*ID)?:?\s*)?(src_[a-zA-Z0-9_-]+)\s*[\)\]]?)([ \t]*[,.;:])?/gi;
  const parts = [];
  let lastIndex = 0;
  let prevWasCitation = false;
  let match;

  while ((match = citationRegex.exec(text)) !== null) {
    const matchStart = match.index;
    const matchEnd = citationRegex.lastIndex;
    const leadingWs = match[1] || "";
    const sourceId = match[3];
    const trailingPunct = (match[4] || "").trim();

    if (matchStart > lastIndex) {
      parts.push(text.slice(lastIndex, matchStart));
      prevWasCitation = false;
    }

    const sourceData = sources?.[sourceId] || sources?.[sourceId.replace("src_", "")];
    const safeUrl = sanitizeHttpUrl(sourceData?.url);
    const title = sourceData?.title || "";

    if (trailingPunct) {
      parts.push(trailingPunct);
    }

    if (safeUrl) {
      const displayLabel = formatSourceLabel(safeUrl);
      if (prevWasCitation || (!trailingPunct && leadingWs)) {
        parts.push(" ");
      } else if (trailingPunct) {
        parts.push(" ");
      }

      parts.push(
        <a
          key={`src-${sourceId}-${matchStart}`}
          href={safeUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="source-citation-pill"
          title={title ? `${title}\n${safeUrl}` : safeUrl}
        >
          <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71" />
            <path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71" />
          </svg>
          <span>{displayLabel}</span>
          <span className="source-citation-arrow" aria-hidden="true">↗</span>
        </a>
      );
      prevWasCitation = true;
    } else if (!trailingPunct && leadingWs) {
      parts.push(leadingWs);
    }

    lastIndex = matchEnd;
  }

  if (lastIndex < text.length) {
    parts.push(text.slice(lastIndex));
  }

  return <>{parts}</>;
}

function RenderInlineRichText({ text, sources = {} }) {
  if (!text) return null;
  const segments = String(text).split(/(\*\*[^*]+\*\*)/g);
  return (
    <>
      {segments.map((seg, i) => {
        if (seg.startsWith("**") && seg.endsWith("**") && seg.length > 4) {
          return (
            <strong key={i}>
              <RenderWithSources text={seg.slice(2, -2)} sources={sources} />
            </strong>
          );
        }
        return <RenderWithSources key={i} text={seg} sources={sources} />;
      })}
    </>
  );
}

function RenderBriefMarkdown({ markdown = "", sources = {} }) {
  if (!markdown || typeof markdown !== "string") {
    return <p className="text-muted text-xs">Briefing document not available for this session.</p>;
  }
  const lines = markdown.replace(/\r\n/g, "\n").split("\n");
  const blocks = [];
  let listItems = [];

  const flushList = (keyPrefix) => {
    if (listItems.length > 0) {
      blocks.push(
        <ul key={`ul-${keyPrefix}`}>
          {listItems.map((li, j) => (
            <li key={j}>
              <RenderInlineRichText text={li} sources={sources} />
            </li>
          ))}
        </ul>
      );
      listItems = [];
    }
  };

  lines.forEach((rawLine, idx) => {
    const line = rawLine.trim();
    if (!line) {
      flushList(idx);
      return;
    }
    if (/^[-*_]{3,}$/.test(line)) {
      flushList(idx);
      blocks.push(<hr key={`hr-${idx}`} />);
      return;
    }
    const hMatch = line.match(/^(#{1,4})\s+(.+)$/);
    if (hMatch) {
      flushList(idx);
      const level = hMatch[1].length;
      if (level <= 2) {
        blocks.push(
          <h3 key={`h-${idx}`}>
            <RenderInlineRichText text={hMatch[2]} sources={sources} />
          </h3>
        );
      } else {
        blocks.push(
          <h4 key={`h-${idx}`}>
            <RenderInlineRichText text={hMatch[2]} sources={sources} />
          </h4>
        );
      }
      return;
    }
    const liMatch = line.match(/^[-*•]\s+(.+)$/);
    if (liMatch) {
      listItems.push(liMatch[1]);
      return;
    }
    flushList(idx);
    blocks.push(
      <p key={`p-${idx}`}>
        <RenderInlineRichText text={line} sources={sources} />
      </p>
    );
  });
  flushList("end");
  return <div className="brief-md-body">{blocks}</div>;
}

function SectorAttribution({ review }) {
  const sectors = review?.sector_accuracy || {};
  const entries = Object.entries(sectors);

  if (entries.length === 0) {
    return (
      <div className="thesis-block">
        <div className="thesis-label is-audit">Sector attribution</div>
        <p className="thesis-prose">No verifiable closing sector attribution stored for this session.</p>
      </div>
    );
  }

  const isPending = Boolean(review?.isPendingReview);
  const verifiableEntries = entries.filter(([, val]) => isPending || val === true || val === false);
  const unverifiedNames = entries.filter(([, val]) => !isPending && val === null).map(([sec]) => sec);
  const matchCount = verifiableEntries.filter(([, val]) => val === true).length;

  return (
    <div className="thesis-block">
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px", flexWrap: "wrap" }}>
        <span className="thesis-label is-audit">Sector attribution</span>
        <span className="tnum text-xs text-tertiary">
          {isPending
            ? `${entries.length} sectors predicted`
            : verifiableEntries.length > 0
              ? `${matchCount} / ${verifiableEntries.length} scorable matched`
              : "No verifiable closing %"}
        </span>
      </div>

      {verifiableEntries.length > 0 && (
        <div className="sector-matrix-grid">
          {verifiableEntries.map(([sector, statusOrHit]) => {
            let label = "Missed";
            let color = "var(--missed-text)";
            if (isPending) {
              const sStr = String(statusOrHit);
              label = sStr.charAt(0).toUpperCase() + sStr.slice(1).toLowerCase();
              color = sStr === "BULLISH" ? "var(--matched-text)" : sStr === "BEARISH" ? "var(--missed-text)" : "var(--text-secondary)";
            } else if (statusOrHit === true) {
              label = "Matched";
              color = "var(--matched-text)";
            }
            return (
              <div className="sector-grid-cell" key={sector}>
                <span className="sector-cell-name" title={sector}>{sector}</span>
                <span className="ledger-status-inline" style={{ color, fontSize: "11.5px" }}>
                  <span className="ledger-status-dot" aria-hidden="true" />
                  <span>{label}</span>
                </span>
              </div>
            );
          })}
        </div>
      )}

      {unverifiedNames.length > 0 && (
        <div style={{ fontSize: "11.5px", color: "var(--text-tertiary)", lineHeight: 1.45 }}>
          <strong style={{ color: "var(--text-secondary)", fontWeight: 500 }}>Excluded (unverified close):</strong>{" "}
          {unverifiedNames.join(" · ")}
        </div>
      )}
    </div>
  );
}

function MacroPulse({ review }) {
  const commodities = Object.values(review?.actual_commodities || {}).filter(
    (item) => item && item.name && ((item.price !== null && Number.isFinite(Number(item.price))) || (item.change_pct !== null && Number.isFinite(Number(item.change_pct))))
  );

  const foreignPredicted = formatFlowLabel(review?.foreign_flow_predicted);
  const foreignActual = review?.isPendingReview ? "Session active" : formatFlowLabel(review?.foreign_flow_actual);
  const foreignCorrect = review?.foreign_flow_correct;
  const usdidr = review?.actual_usdidr;
  const isUsdNumeric = Number.isFinite(Number(usdidr)) && Number(usdidr) > 0;

  return (
    <div className="thesis-block">
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px" }}>
        <span className="thesis-label is-audit">Cross-asset &amp; liquidity</span>
        <span className="text-xs text-tertiary">{review?.isPendingReview ? "Prior close snapshot" : "Close snapshot"}</span>
      </div>
      <div className="macro-tape-strip">
        <div className="macro-tape-row liquidity-row">
          <div className="macro-strip-cell">
            <div className="macro-cell-head">Foreign Flow (IDX)</div>
            <div className="macro-cell-val tnum" style={{ color: foreignActual === "Unverified" ? "var(--warning-text)" : "var(--text-primary)" }}>
              {foreignActual}
            </div>
            <div className="macro-cell-sub">
              <span className="macro-sub-label">Exp: {foreignPredicted}</span>
              {!review?.isPendingReview && foreignCorrect !== undefined && foreignCorrect !== null && (
                <span className={`macro-match-tag ${foreignCorrect ? "is-match" : "is-miss"}`}>
                  {foreignCorrect ? "Matched" : "Missed"}
                </span>
              )}
            </div>
          </div>

          <div className="macro-strip-cell">
            <div className="macro-cell-head">USD / IDR</div>
            <div className="macro-cell-val tnum">
              {isUsdNumeric ? `Rp ${formatNumber(usdidr)}` : (usdidr && usdidr !== "Illustrative" ? String(usdidr) : "Unavailable")}
            </div>
            <div className="macro-cell-sub tnum">
              {review?.isPendingReview
                ? (review?.previous_close_date ? `Prior close (${formatHeaderDate(review.previous_close_date)})` : "Prior close ref")
                : (Number.isFinite(Number(review?.usdidr_change_pct)) && Math.abs(Number(review.usdidr_change_pct)) <= 2.5
                    ? `${formatPct(review.usdidr_change_pct)} 1D · ${review?.usdidr_change_source === "consecutive_spot_close" ? "Spot close" : "Session close"}`
                    : "Session close")}
            </div>
          </div>
        </div>

        {commodities.length > 0 && (
          <div
            className="macro-tape-row commodities-row"
            style={{ gridTemplateColumns: `repeat(${Math.min(4, commodities.length)}, minmax(0, 1fr))` }}
          >
            {commodities.map((item) => {
              const hasPrice = item.price !== null && item.price !== undefined && Number.isFinite(Number(item.price)) && Number(item.price) > 0;
              const hasChange = item.change_pct !== null && item.change_pct !== undefined && Number.isFinite(Number(item.change_pct));
              const change = Number(item.change_pct || 0);
              const isUp = change >= 0;
              return (
                <div className="macro-strip-cell" key={item.ticker || item.name}>
                  <div className="macro-cell-head" title={item.name}>{item.name}</div>
                  {hasPrice ? (
                    <>
                      <div className="macro-cell-val tnum">{formatCommodityPrice(item)}</div>
                      {hasChange ? (
                        <div className={`macro-cell-sub tnum ${isUp ? "text-matched" : "text-missed"}`}>
                          {formatPct(item.change_pct)} 1D
                        </div>
                      ) : item.parse_confidence === "low" ? (
                        <div className="macro-cell-sub" style={{ color: "var(--warning-text)" }} title="Extracted from web news snippet without direct futures quote">
                          Web ref · low conf
                        </div>
                      ) : null}
                    </>
                  ) : (
                    <>
                      <div className={`macro-cell-val tnum ${isUp ? "text-matched" : "text-missed"}`}>
                        {formatPct(item.change_pct)} 1D
                      </div>
                      <div className="macro-cell-sub">Price unavailable</div>
                    </>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}

function cleanWatchlistNote(ticker, note) {
  if (!note || typeof note !== "string") return "";
  let clean = note
    .replace(new RegExp(`^${ticker}[:\\s-]+`, "i"), "")
    .replace(/,\s*src_[a-zA-Z0-9_-]+/gi, "")
    .replace(/[\(\[]?\s*src_[a-zA-Z0-9_-]+\s*[\)\]]?/gi, "")
    .replace(/\(\s*,?\s*/g, "(")
    .replace(/,\s*\)/g, ")")
    .replace(/\(\s*\)/g, "")
    .replace(/^[-,:\s]+/, "")
    .replace(/[-,:\s]+$/, "")
    .trim();
  clean = clean.replace(/No price change provided for [^,]+,\s*but expected to be/i, "Expected to be");
  return clean;
}

function ActionableMarketSetup({ review }) {
  const pivot = Number(review?.premarket_pivot || review?.ihsg_prev || review?.ihsg_close || 0);
  const s1 = Number(review?.premarket_s1 || review?.dynamic_s1 || (pivot ? Math.round(pivot * 0.993) : 0));
  const r1 = Number(review?.premarket_r1 || review?.dynamic_r1 || (pivot ? Math.round(pivot * 1.007) : 0));

  const focusWatchlist = Array.isArray(review?.actionable_watchlist) ? review.actionable_watchlist : [];

  if (!pivot && focusWatchlist.length === 0) return null;

  const detailedTickers = [];
  const compactTickers = [];
  focusWatchlist.forEach((item) => {
    const cleaned = cleanWatchlistNote(item.ticker, item.note);
    const isGeneric = !cleaned || /Sector catalyst from morning brief/i.test(cleaned);
    if (isGeneric) {
      compactTickers.push(item.ticker);
    } else {
      detailedTickers.push({ ...item, cleanedNote: cleaned });
    }
  });

  return (
    <div className="thesis-block" style={{ marginTop: "4px" }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px", flexWrap: "wrap" }}>
        <span className="thesis-label is-audit">Pre-market levels &amp; watchlist</span>
        <span className="text-xs text-tertiary">
          {review?.premarket_s1 ? "Morning brief levels" : review?.dynamic_s1 ? "14D ATR band" : "Estimated ±0.7% band"}
        </span>
      </div>

      {pivot > 0 && (
        <div className="actionable-levels-strip">
          <div className="level-box">
            <span className="level-label">S1 Support</span>
            <span className="level-val tnum text-missed">{formatNumber(Math.round(s1))}</span>
          </div>
          <div className="level-box pivot-box">
            <span className="level-label">Pivot</span>
            <span className="level-val tnum text-primary">{formatNumber(Math.round(pivot))}</span>
          </div>
          <div className="level-box">
            <span className="level-label">R1 Resistance</span>
            <span className="level-val tnum text-matched">{formatNumber(Math.round(r1))}</span>
          </div>
        </div>
      )}

      {detailedTickers.length > 0 && (
        <div className="focus-ticker-grid" style={{ marginTop: "6px" }}>
          {detailedTickers.slice(0, 8).map((item) => (
            <div className="focus-ticker-cell" key={item.ticker}>
              <div className="ticker-cell-top">
                <span className="ticker-symbol tnum">{item.ticker}</span>
                <span className={`ticker-bias ${item.bias === "BULLISH" ? "text-matched" : (item.bias === "DEFENSIVE" ? "text-warning" : "text-muted")}`}>
                  {item.bias}
                </span>
              </div>
              <div className="ticker-cell-note">
                <RenderWithSources text={item.cleanedNote} sources={review?.sources} />
              </div>
            </div>
          ))}
        </div>
      )}

      {compactTickers.length > 0 && (
        <div style={{ display: "flex", alignItems: "center", gap: "6px", flexWrap: "wrap", marginTop: "6px" }}>
          <span className="text-xs text-muted">Focus tickers:</span>
          {compactTickers.map((t) => (
            <span
              key={t}
              className="tnum text-xs"
              style={{
                padding: "2px 8px",
                borderRadius: "8px",
                background: "var(--surface-subtle)",
                border: "1px solid var(--border-subtle)",
                color: "var(--text-primary)",
                fontWeight: 600,
              }}
            >
              {t}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

function HeuristicRuleItem({ lesson, index }) {
  const text = cleanNarrative(lesson);

  let trigger = "";
  let impact = "";

  if (/^Ketika\s+/i.test(text) && /\bmaka\s+/i.test(text)) {
    const withoutKetika = text.replace(/^Ketika\s+/i, "");
    const parts = withoutKetika.split(/\bmaka\s+/i);
    trigger = parts[0]?.replace(/,?\s*terjadi\s*$/i, "").trim() || "";
    impact = parts.slice(1).join(" ")?.trim() || "";
  } else if (text.includes("–") || text.includes(" - ")) {
    const parts = text.split(/\s+[-–]\s+/);
    trigger = parts[0]?.trim() || text;
    impact = parts.slice(1).join(" - ")?.trim() || "";
  }

  return (
    <div
      style={{
        padding: "12px 14px",
        background: "var(--surface-subtle)",
        border: "1px solid var(--border-subtle)",
        borderLeft: "3px solid var(--accent-brand)",
        borderRadius: "12px",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "6px", gap: "8px" }}>
        <span className="tnum text-xs font-semibold" style={{ color: "var(--accent-brand)" }}>
          Extracted Rule #{index + 1}
        </span>
        <span className="text-xs" style={{ color: "var(--matched-text)", fontWeight: 500 }}>→ Candidate for 06:55 brief</span>
      </div>

      {trigger && impact ? (
        <div style={{ fontSize: "13px", lineHeight: 1.55, color: "var(--text-secondary)" }}>
          <strong style={{ color: "var(--text-primary)" }}>When:</strong> {trigger}{" "}
          <strong style={{ color: "var(--matched-text)" }}>→ Then:</strong> {impact}
        </div>
      ) : (
        <p style={{ fontSize: "13px", lineHeight: 1.55, color: "var(--text-primary)", margin: 0 }}>{text}</p>
      )}
    </div>
  );
}

function FlatAuditChapter({ review, onOpenMemory }) {
  const [showAllDrivers, setShowAllDrivers] = useState(false);

  const lessons = (review?.lessons || []).slice(0, 2);
  const rawDrivers = [
    ...(review?.rca_unanticipated || []).map((text) => ({ type: "Unanticipated", color: "var(--missed-text)", text: cleanNarrative(text) })),
    ...(review?.rca_underestimated || []).map((text) => ({ type: "Underestimated", color: "var(--warning-text)", text: cleanNarrative(text) })),
    ...(review?.rca_overestimated || []).map((text) => ({ type: "Overweighted", color: "var(--accent-brand)", text: cleanNarrative(text) })),
  ].filter((d) => d.text);

  const seenKeys = new Set();
  const uniqueDrivers = rawDrivers.filter((d) => {
    const norm = d.text.toLowerCase().slice(0, 36);
    if (seenKeys.has(norm)) return false;
    seenKeys.add(norm);
    return true;
  });

  const visibleDrivers = showAllDrivers ? uniqueDrivers : uniqueDrivers.slice(0, 5);

  if (uniqueDrivers.length === 0 && lessons.length === 0) {
    return (
      <div style={{ padding: "18px 0", color: "var(--text-tertiary)", fontSize: "13px" }}>
        {review?.isPendingReview
          ? "Session in progress. Post-market evaluation and RCA run at 20:00 WIB."
          : "No variance drivers or extracted rules recorded for this session."}
      </div>
    );
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "20px" }}>
      {uniqueDrivers.length > 0 && (
        <div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "8px" }}>
            <span className="thesis-label is-audit">Variance attribution ({uniqueDrivers.length})</span>
            {uniqueDrivers.length > 5 && (
              <button
                type="button"
                className="scrubber-step-btn"
                onClick={() => setShowAllDrivers(!showAllDrivers)}
              >
                {showAllDrivers ? "Show top 5" : `Show all ${uniqueDrivers.length}`}
              </button>
            )}
          </div>
          <div className="rca-flat-list">
            {visibleDrivers.map((item, idx) => (
              <div key={idx} className="rca-flat-row">
                <span className="rca-flat-tag" style={{ color: item.color }}>{item.type}</span>
                <span style={{ color: "var(--text-secondary)", flex: 1 }}>
                  <RenderWithSources text={item.text} sources={review?.sources} />
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {lessons.length > 0 && (
        <div style={{ display: "flex", flexDirection: "column", gap: "10px", paddingTop: "8px", borderTop: "1px solid var(--border-subtle)" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
            <span className="thesis-label is-audit">Extracted session rules ({lessons.length})</span>
            <button type="button" className="scrubber-step-btn" onClick={onOpenMemory}>
              Browse memory vault →
            </button>
          </div>
          {lessons.map((lesson, idx) => (
            <HeuristicRuleItem key={idx} lesson={lesson} index={idx} />
          ))}
        </div>
      )}
    </div>
  );
}

function HistoryRow({ review, isSelected, onSelectSession }) {
  const [expanded, setExpanded] = useState(false);
  const isUp = Number(review.ihsg_actual_pct) >= 0;
  const isPending = Boolean(review.isPendingReview);
  const accuracyNum = Math.min(100, Math.max(0, Number(review.accuracy_score) || 0));

  const secEntries = Object.entries(review.sector_accuracy || {});
  const secVerifiable = secEntries.filter(([, hit]) => hit === true || hit === false);
  const secMatches = secVerifiable.filter(([, hit]) => hit === true).length;
  const secTotal = secVerifiable.length;

  const rowUsdIdr = Number.isFinite(Number(review.actual_usdidr))
    ? `Rp ${formatNumber(review.actual_usdidr)}`
    : "—";

  const flowLabel = formatFlowLabel(review.foreign_flow_actual);
  const callLower = String(review.ihsg_predicted || "").toLowerCase();
  const callColor = callLower.includes("bull") ? "var(--matched-text)" : callLower.includes("bear") ? "var(--missed-text)" : "var(--text-secondary)";

  const verdictColor = isPending
    ? "var(--warning-text)"
    : review.ihsg_correct
      ? "var(--matched-text)"
      : "var(--missed-text)";

  return (
    <>
      <tr
        onClick={() => setExpanded(!expanded)}
        className={isSelected ? "is-selected" : ""}
      >
        <td className="tnum" style={{ whiteSpace: "nowrap", fontWeight: 500, color: "var(--text-primary)" }}>
          <svg
            className={`chevron-icon ${expanded ? "rotated" : ""}`}
            width="12"
            height="12"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.4"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <polyline points="9 18 15 12 9 6" />
          </svg>
          {formatHeaderDate(review.date)}
        </td>
        <td style={{ whiteSpace: "nowrap" }}>
          <span style={{ color: callColor, fontWeight: 600, display: "inline-flex", alignItems: "center", gap: "4px" }}>
            <SignalIcon variant={callLower.includes("bull") ? "up" : callLower.includes("bear") ? "down" : "flat"} size={11} />
            <span>{review.ihsg_predicted || "Insufficient Data"}</span>
          </span>
          {review.ihsg_confidence != null && (
            <span className="tnum" style={{ color: "var(--text-tertiary)", marginLeft: "6px", fontSize: "12px" }}>
              {review.ihsg_confidence}%
            </span>
          )}
        </td>
        <td style={{ whiteSpace: "nowrap", color: "var(--text-secondary)" }}>
          {isPending ? "In progress" : (review.ihsg_actual || "—")}
        </td>
        <td style={{ whiteSpace: "nowrap", color: flowLabel === "Unverified" ? "var(--warning-text)" : "var(--text-secondary)" }}>
          {flowLabel}
          {!isPending && review.foreign_flow_correct !== undefined && review.foreign_flow_correct !== null && (
            <span className={review.foreign_flow_correct ? "text-matched" : "text-missed"} style={{ marginLeft: "5px", fontSize: "11px" }}>
              ({review.foreign_flow_correct ? "Match" : "Miss"})
            </span>
          )}
        </td>
        <td className="tnum" style={{ textAlign: "right", whiteSpace: "nowrap", fontWeight: 600 }}>
          {isPending ? (
            <span className="text-muted">Pending</span>
          ) : (
            <span className={isUp ? "text-matched" : "text-missed"}>{formatPct(review.ihsg_actual_pct)}</span>
          )}
        </td>
        <td className="tnum" style={{ textAlign: "right", whiteSpace: "nowrap", color: "var(--text-secondary)" }}>
          {isPending
            ? `${secEntries.length} tracked`
            : (secTotal > 0 ? `${secMatches}/${secTotal} (${Math.round((secMatches / secTotal) * 100)}%)` : "—")}
        </td>
        <td className="tnum" style={{ textAlign: "right", whiteSpace: "nowrap", fontWeight: 600 }}>
          {isPending ? "—" : `${formatNumber(accuracyNum)}%`}
        </td>
        <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
          <span className="ledger-status-inline" style={{ color: verdictColor }}>
            <SignalIcon variant={isPending ? "pending" : review.ihsg_correct ? "matched" : "missed"} size={11} />
            <span>{isPending ? "Live" : review.ihsg_correct ? "Matched" : "Missed"}</span>
          </span>
        </td>
      </tr>
      {expanded && (
        <tr className="expanded-row">
          <td colSpan="8" style={{ padding: 0 }}>
            <div className="expanded-panel" style={{ backgroundColor: "var(--surface-subtle)" }}>
              <div className="expanded-grid" style={{ borderRadius: "14px" }}>
                <div className="detail-item">
                  <div className="detail-label">Foreign Flow</div>
                  <div className="detail-value">{flowLabel}</div>
                  <div className="detail-sub">
                    Exp: {formatFlowLabel(review.foreign_flow_predicted)}
                  </div>
                </div>
                <div className="detail-item">
                  <div className="detail-label">USD / IDR</div>
                  <div className="detail-value tnum">{rowUsdIdr}</div>
                  <div className="detail-sub">Session close</div>
                </div>
                <div className="detail-item">
                  <div className="detail-label">Verifiable Sector Checks</div>
                  <div className="detail-sub">
                    {secVerifiable.length > 0 ? (
                      <div style={{ display: "flex", gap: "6px", flexWrap: "wrap", marginTop: "4px" }}>
                        {secVerifiable.map(([sec, hit]) => (
                          <span key={sec} className="sector-tile" style={{ fontSize: "10.5px", padding: "2px 7px", borderRadius: "6px" }}>
                            {sec}: <span className={hit ? "text-matched" : "text-missed"}>{hit ? "Match" : "Miss"}</span>
                          </span>
                        ))}
                      </div>
                    ) : (
                      "No scorable sector closing % in feed"
                    )}
                  </div>
                </div>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "12px", marginTop: "12px", flexWrap: "wrap" }}>
                {review.lessons && review.lessons.length > 0 ? (
                  <div className="expanded-lesson" style={{ flex: "1 1 360px", margin: 0, borderTop: "none", paddingTop: 0 }}>
                    <div className="detail-label" style={{ marginBottom: "4px" }}>Session Extracted Lesson</div>
                    <p className="expanded-lesson-text">&ldquo;{cleanNarrative(review.lessons[0])}&rdquo;</p>
                  </div>
                ) : (
                  <span className="text-xs text-muted">No lesson recorded for this session.</span>
                )}
                {onSelectSession && (
                  <button
                    type="button"
                    className="table-jump-btn"
                    onClick={(e) => {
                      e.stopPropagation();
                      onSelectSession(review.date);
                      window.scrollTo({ top: 0, behavior: "smooth" });
                    }}
                  >
                    Load in stage ↑
                  </button>
                )}
              </div>
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

/**
 * Apply light/dark theme attribute atomically in one layout/paint frame so
 * buttons and status pills do not crossfade asynchronously over already-flipped cards.
 */
function applyThemeAtomically(nextTheme) {
  if (typeof document === "undefined") return;
  const root = document.documentElement;
  root.setAttribute("data-theme-switching", "true");
  root.setAttribute("data-theme", nextTheme);
  window.getComputedStyle(root).getPropertyValue("color");
  window.requestAnimationFrame(() => {
    window.requestAnimationFrame(() => {
      root.removeAttribute("data-theme-switching");
    });
  });
}

export default function Dashboard() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [theme, setTheme] = useState("dark");
  const [filter, setFilter] = useState("all");
  const [historyPage, setHistoryPage] = useState(1);
  const [selectedDate, setSelectedDate] = useState(null);
  const [currentView, setCurrentView] = useState("market");
  const [storyChapter, setStoryChapter] = useState("thesis"); // 'thesis' | 'sectors' | 'audit'
  const [marketStatus, setMarketStatus] = useState({ isOpen: false, status: "closed", label: "IDX Closed" });
  const [briefModalOpen, setBriefModalOpen] = useState(false);
  const [briefMarkdown, setBriefMarkdown] = useState("");
  const [briefSources, setBriefSources] = useState({});
  const [briefLoading, setBriefLoading] = useState(false);
  const [methodologyOpen, setMethodologyOpen] = useState(false);
  const [lineageOpen, setLineageOpen] = useState(false);
  const [pipelineStatusOpen, setPipelineStatusOpen] = useState(false);
  const [activeBenchTab, setActiveBenchTab] = useState(null); // null | 'trajectory' | 'baselines' | 'calibration'
  const [activeKpiModal, setActiveKpiModal] = useState(null);
  const [cmdOpen, setCmdOpen] = useState(false);

  const HISTORY_PAGE_SIZE = 8;

  const dashboard = useMemo(() => {
    if (!data) return null;

    const reviews = data.reviews || [];
    const latest = reviews[0];
    const evaluatedReviews = reviews.filter((r) => !r.isPendingReview);
    const wins = evaluatedReviews.filter((review) => review.ihsg_correct).length;
    const winRate = evaluatedReviews.length ? ((wins / evaluatedReviews.length) * 100).toFixed(1) : "0.0";
    const avgAccuracy = Number(data.stats?.avgAccuracy || 0).toFixed(1);

    let totalSectorChecks = 0;
    let totalSectorHits = 0;
    evaluatedReviews.forEach((r) => {
      Object.values(r.sector_accuracy || {}).forEach((hit) => {
        if (hit === true || hit === false) {
          totalSectorChecks += 1;
          if (hit === true) totalSectorHits += 1;
        }
      });
    });
    const computedSectorRate = totalSectorChecks > 0 ? ((totalSectorHits / totalSectorChecks) * 100).toFixed(1) : "0.0";
    const sectorHitRate = data.stats?.sectorAccuracy != null ? Number(data.stats.sectorAccuracy).toFixed(1) : computedSectorRate;
    const totalLessons = data.stats?.totalLessonsCount ?? data.nexusStats?.all_lessons?.length ?? reviews.reduce((acc, r) => acc + (r.lessons?.length || 0), 0);
    const quarantinedLessonsCount = data.stats?.quarantinedLessonsCount ?? data.nexusStats?.rejected_lessons?.length ?? 0;

    return {
      stats: data.stats || {},
      reviews,
      evaluatedReviews,
      latest,
      avgAccuracy,
      winRate: data.stats?.directionAccuracy != null ? Number(data.stats.directionAccuracy).toFixed(1) : winRate,
      wins: data.stats?.directionCorrectCount ?? wins,
      evaluatedCount: data.stats?.directionScorableSessions ?? evaluatedReviews.length,
      totalSectorChecks: data.stats?.sectorVerifiableCount ?? totalSectorChecks,
      totalSectorHits: data.stats?.sectorCorrectCount ?? totalSectorHits,
      sectorHitRate,
      totalLessons,
      quarantinedLessonsCount,
      isDemo: Boolean(data.isDemo),
    };
  }, [data]);

  const activeReview = useMemo(() => {
    if (!dashboard) return null;
    if (!selectedDate) return dashboard.latest;
    return dashboard.reviews.find((r) => r.date === selectedDate) || dashboard.latest;
  }, [dashboard, selectedDate]);

  const handleOpenBriefModal = async (date) => {
    if (!date) return;
    setBriefModalOpen(true);
    setBriefLoading(true);
    try {
      const res = await fetch(`/api/brief/${date}`);
      if (res.ok) {
        const json = await res.json();
        setBriefMarkdown(json.markdown || "");
        setBriefSources(json.sources && Object.keys(json.sources).length > 0 ? json.sources : (activeReview?.sources || {}));
      } else {
        setBriefMarkdown("Briefing document not available for this session.");
        setBriefSources(activeReview?.sources || {});
      }
    } catch (e) {
      setBriefMarkdown("Failed to load brief markdown: " + e.message);
      setBriefSources(activeReview?.sources || {});
    } finally {
      setBriefLoading(false);
    }
  };

  const statsAbortRef = useRef(null);

  const loadStats = useCallback(() => {
    if (statsAbortRef.current) {
      statsAbortRef.current.abort();
    }
    const controller = new AbortController();
    statsAbortRef.current = controller;
    setLoading(true);
    setError(null);

    fetch("/api/stats", { signal: controller.signal })
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then((json) => {
        if (!json.success) {
          throw new Error(json.error || "Dashboard data unavailable");
        }
        setData(json);
        setLoading(false);
      })
      .catch((err) => {
        if (err?.name === "AbortError") return;
        console.error(err);
        setError(err.message || "Unable to reach data feed");
        setLoading(false);
      });
  }, []);

  useEffect(() => {
    const savedTheme = localStorage.getItem("nexus-theme") || "dark";
    setTheme(savedTheme);
    if (document.documentElement.getAttribute("data-theme") !== savedTheme) {
      applyThemeAtomically(savedTheme);
    }

    loadStats();
    return () => {
      if (statsAbortRef.current) statsAbortRef.current.abort();
    };
  }, [loadStats]);

  useEffect(() => {
    const holidays = data?.holidays || {};
    setMarketStatus(getIdxMarketStatus(holidays));
    const statusTimer = setInterval(() => {
      setMarketStatus(getIdxMarketStatus(holidays));
    }, 15000);
    return () => clearInterval(statusTimer);
  }, [data?.holidays]);

  useEffect(() => {
    const handleGlobalKey = (e) => {
      const target = e.target;
      const isEditable =
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable);

      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((prev) => !prev);
      } else if (e.key === "/" && !e.metaKey && !e.ctrlKey && !e.altKey && !isEditable) {
        e.preventDefault();
        setCmdOpen(true);
      }
    };
    window.addEventListener("keydown", handleGlobalKey);
    return () => window.removeEventListener("keydown", handleGlobalKey);
  }, []);

  const toggleTheme = () => {
    const nextTheme = theme === "dark" ? "light" : "dark";
    setTheme(nextTheme);
    localStorage.setItem("nexus-theme", nextTheme);
    applyThemeAtomically(nextTheme);
  };

  const filteredReviews = useMemo(() => {
    if (!dashboard) return [];
    if (filter === "matched") return dashboard.reviews.filter((r) => r.ihsg_correct === true);
    if (filter === "missed") return dashboard.reviews.filter((r) => !r.isPendingReview && r.ihsg_correct === false);
    return dashboard.reviews;
  }, [dashboard, filter]);

  const totalHistoryPages = Math.max(1, Math.ceil(filteredReviews.length / HISTORY_PAGE_SIZE));
  const safeHistoryPage = Math.min(historyPage, totalHistoryPages);
  const paginatedReviews = useMemo(() => {
    const start = (safeHistoryPage - 1) * HISTORY_PAGE_SIZE;
    return filteredReviews.slice(start, start + HISTORY_PAGE_SIZE);
  }, [filteredReviews, safeHistoryPage]);

  if (loading) {
    return <StageLoader label="Syncing IDX accountability ledger..." />;
  }

  if (error || !dashboard) {
    return (
      <main className="center-state" style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center", padding: "24px", background: "var(--canvas)" }}>
        <div
          className="stage-card"
          style={{
            maxWidth: "460px",
            width: "100%",
            padding: "28px 24px",
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            textAlign: "center",
            gap: "12px",
          }}
        >
          <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="var(--missed-text)" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
            <line x1="12" y1="9" x2="12" y2="13" />
            <line x1="12" y1="17" x2="12.01" y2="17" />
          </svg>
          <h1 style={{ fontSize: "17px", fontWeight: 600, color: "var(--text-primary)", margin: 0 }}>Dashboard Feed Unavailable</h1>
          <p style={{ fontSize: "13px", color: "var(--text-secondary)", margin: 0, lineHeight: 1.5 }}>
            {error || "Unable to load verified IDX market intelligence data."}
          </p>
          <button
            type="button"
            className="stage-pill-btn"
            style={{ minHeight: "44px", padding: "0 20px", marginTop: "4px", color: "var(--text-primary)", borderColor: "var(--accent-border)", background: "var(--accent-soft)" }}
            onClick={loadStats}
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8" />
              <path d="M21 3v5h-5" />
            </svg>
            <span>Retry Connection</span>
          </button>
        </div>
      </main>
    );
  }

  const toggleBenchTab = (tab) => {
    setActiveBenchTab((prev) => (prev === tab ? null : tab));
  };

  const payoffStats = data?.nexusStats?.payoff || data?.stats?.payoff || {};
  const longBps = payoffStats?.long_only_total_bps;
  const longPayoffLabel = longBps != null
    ? `${longBps >= 0 ? "+" : ""}${(Number(longBps) / 100).toFixed(2)}% Long`
    : "Payoff";

  const calibration = data?.nexusStats?.calibration || data?.stats?.calibration || {};
  const ciLower = data?.stats?.directionCi95?.lower_pct ?? data?.nexusStats?.direction_ci_95?.lower_pct ?? "—";
  const ciUpper = data?.stats?.directionCi95?.upper_pct ?? data?.nexusStats?.direction_ci_95?.upper_pct ?? "—";
  const brierDisplay = calibration?.brier_score != null ? Number(calibration.brier_score).toFixed(4) : "—";

  return (
    <div className="stage-shell">
      {/* Unified Top Masthead (Zero redundant Context Strip / Sidebar) */}
      <header className="stage-masthead">
        <div className="stage-masthead-inner">
          <div className="stage-masthead-top">
            <div
              className="stage-brand"
              onClick={() => setCurrentView("market")}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setCurrentView("market"); } }}
            >
              <div className="stage-brand-mark">Nx</div>
              <div>
                <h1 className="stage-brand-title" style={{ margin: 0 }}>Nexus</h1>
                <div className="stage-brand-sub">IDX Accountability Terminal · {data?.pipelineHealth?.isStale ? "Feed Paused" : "Vault Synced"}</div>
              </div>
            </div>

            <div className="stage-masthead-mobile-right">
              <div
                className={`market-status-chip is-${marketStatus.status}`}
                title={marketStatus.detail || marketStatus.label}
              >
                <span className={`live-dot ${marketStatus.isOpen ? "dot-open" : (marketStatus.status === "recess" ? "dot-amber" : "dot-closed")}`} />
                <span>{marketStatus.label}</span>
              </div>

              <button
                type="button"
                className="theme-toggle-btn"
                onClick={toggleTheme}
                title={`Switch to ${theme === "dark" ? "Light" : "Dark"} Mode`}
                aria-label="Toggle theme"
              >
                {theme === "dark" ? (
                  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <circle cx="12" cy="12" r="5" />
                    <line x1="12" y1="1" x2="12" y2="3" />
                    <line x1="12" y1="21" x2="12" y2="23" />
                    <line x1="4.22" y1="4.22" x2="5.64" y2="5.64" />
                    <line x1="18.36" y1="18.36" x2="19.78" y2="19.78" />
                    <line x1="1" y1="12" x2="3" y2="12" />
                    <line x1="21" y1="12" x2="23" y2="12" />
                    <line x1="4.22" y1="19.78" x2="5.64" y2="18.36" />
                    <line x1="18.36" y1="5.64" x2="19.78" y2="4.22" />
                  </svg>
                ) : (
                  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
                  </svg>
                )}
              </button>
            </div>
          </div>

          <div className="stage-masthead-actions">
            <button
              type="button"
              className="stage-pill-btn"
              onClick={() => setCmdOpen(true)}
              aria-label="Search sessions and actions"
              title="Search sessions and actions"
            >
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                <circle cx="11" cy="11" r="8" />
                <path d="m21 21-4.3-4.3" />
              </svg>
              <span>Search</span>
            </button>

            <button
              type="button"
              className="stage-pill-btn"
              onClick={() => setPipelineStatusOpen(true)}
              title="Pipeline Automation Status"
            >
              Status
            </button>

            <button
              type="button"
              className="stage-pill-btn"
              onClick={() => setLineageOpen(true)}
              title="Cryptographic Lock & Data Lineage"
            >
              Lineage
            </button>

            <button
              type="button"
              className="stage-pill-btn"
              onClick={() => setMethodologyOpen(true)}
              title="Scoring Methodology & Audit Guide"
            >
              Guide
            </button>
          </div>
        </div>
      </header>

      <main className="stage-container">
        {(data?.pipelineHealth?.isStale || data?.pipelineHealth?.mockDataDetected) && (
          <div className="pipeline-alert-strip" role="status">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="var(--warning-text)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
              <line x1="12" y1="9" x2="12" y2="13" />
              <line x1="12" y1="17" x2="12.01" y2="17" />
            </svg>
            <span>
              {data?.pipelineHealth?.staleMessage || ""}
              {data?.pipelineHealth?.isStale && data?.pipelineHealth?.mockDataDetected ? " · " : ""}
              {data?.pipelineHealth?.mockDataMessage || ""}
            </span>
          </div>
        )}
        {currentView === "market" && (
          <>
            {/* 1. Interactive 49-Day Diverging Bar Scrubber */}
            <SessionScrubber
              reviews={dashboard.reviews}
              selectedDate={selectedDate}
              onSelectDate={setSelectedDate}
              latestDate={dashboard.latest?.date}
              formatHeaderDate={formatHeaderDate}
              formatPct={formatPct}
            />

            {/* 2. Collapsible Payoff / Baseline / Calibration Analytics Drawer */}
            {activeBenchTab && (
              <section className="stage-card" style={{ padding: "18px 22px" }} aria-label="Quantitative performance drawer">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "10px", flexWrap: "wrap", marginBottom: "10px" }}>
                  <div className="chapters-tabs">
                    <button
                      type="button"
                      className={`chapter-tab-btn ${activeBenchTab === "trajectory" ? "active" : ""}`}
                      onClick={() => setActiveBenchTab("trajectory")}
                    >
                      Equity Curve ({longPayoffLabel})
                    </button>
                    <button
                      type="button"
                      className={`chapter-tab-btn ${activeBenchTab === "baselines" ? "active" : ""}`}
                      onClick={() => setActiveBenchTab("baselines")}
                    >
                      Naive Baselines
                    </button>
                    <button
                      type="button"
                      className={`chapter-tab-btn ${activeBenchTab === "calibration" ? "active" : ""}`}
                      onClick={() => setActiveBenchTab("calibration")}
                    >
                      Calibration &amp; Brier
                    </button>
                  </div>

                  <button
                    type="button"
                    className="scrubber-step-btn"
                    onClick={() => setActiveBenchTab(null)}
                  >
                    <span>Hide analytics</span>
                    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                      <path d="M18 6 6 18" />
                      <path d="m6 6 12 12" />
                    </svg>
                  </button>
                </div>

                {activeBenchTab === "trajectory" && (
                  <PayoffTrajectoryChart
                    reviews={dashboard.reviews}
                    payoffStats={payoffStats}
                  />
                )}
                {activeBenchTab === "baselines" && (
                  <BenchmarkComparisonBars
                    nStats={data?.nexusStats || data?.stats || {}}
                  />
                )}
                {activeBenchTab === "calibration" && (
                  <ConfidenceCalibrationVisual
                    calibration={calibration}
                  />
                )}
              </section>
            )}

            {/* 3. Confrontation Hero: 06:55 Locked Call vs 16:00 IDX Close */}
            <ConfrontationHero
              review={activeReview}
              calibratedConfidencePct={calibration?.calibrated_confidence_pct}
              onOpenLineage={() => setLineageOpen(true)}
              formatHeaderDate={formatHeaderDate}
              formatNumber={formatNumber}
              formatPct={formatPct}
              formatFlowLabel={formatFlowLabel}
            />

            {/* 4. 3-Chapter Story Deck */}
            {activeReview && (
              <section className="stage-card chapters-card" aria-label="Session analysis chapters">
                <div className="chapters-head">
                  <div className="chapters-tabs" role="tablist">
                    <button
                      type="button"
                      role="tab"
                      aria-selected={storyChapter === "thesis"}
                      className={`chapter-tab-btn ${storyChapter === "thesis" ? "active" : ""}`}
                      onClick={() => setStoryChapter("thesis")}
                    >
                      01 · Thesis vs Close
                    </button>
                    <button
                      type="button"
                      role="tab"
                      aria-selected={storyChapter === "sectors"}
                      className={`chapter-tab-btn ${storyChapter === "sectors" ? "active" : ""}`}
                      onClick={() => setStoryChapter("sectors")}
                    >
                      02 · Sectors &amp; Macro
                    </button>
                    <button
                      type="button"
                      role="tab"
                      aria-selected={storyChapter === "audit"}
                      className={`chapter-tab-btn ${storyChapter === "audit" ? "active" : ""}`}
                      onClick={() => setStoryChapter("audit")}
                    >
                      03 · Audit &amp; Rules
                    </button>
                  </div>

                  {activeReview.date && (
                    <button
                      type="button"
                      className="stage-pill-btn"
                      onClick={() => handleOpenBriefModal(activeReview.date)}
                    >
                      Full Morning Brief →
                    </button>
                  )}
                </div>

                {storyChapter === "thesis" && (
                  <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
                    <div className="thesis-grid">
                      <div className="thesis-block">
                        <div className="thesis-label">06:55 Pre-market thesis</div>
                        <p className="thesis-prose">
                          {activeReview.isPendingReview ? (
                            <RenderWithSources text={cleanNarrative(activeReview.summary) || "Pre-market brief sealed before IDX open."} sources={activeReview.sources} />
                          ) : activeReview.premarket_summary ? (
                            <RenderWithSources text={cleanNarrative(activeReview.premarket_summary)} sources={activeReview.sources} />
                          ) : (
                            "No stored pre-market summary for this historical session."
                          )}
                        </p>
                      </div>

                      <div className="thesis-block">
                        <div className="thesis-label is-audit">20:00 Post-market verification</div>
                        <p className="thesis-prose is-primary">
                          {activeReview.isPendingReview ? (
                            "Trading day is active — post-market audit against IDX close and RCA extraction run automatically at 20:00 WIB."
                          ) : (
                            <>
                              <RenderWithSources text={cleanNarrative(activeReview.summary)} sources={activeReview.sources} />
                              {!activeReview.summary && "No summary logged."}
                            </>
                          )}
                        </p>
                      </div>
                    </div>

                    {activeReview.key_risk && (
                      <div className="chapter-risk-well">
                        <strong style={{ color: "var(--missed-text)", marginRight: "8px" }}>Key Risk Factor:</strong>
                        <RenderWithSources text={cleanNarrative(activeReview.key_risk)} sources={activeReview.sources} />
                      </div>
                    )}
                  </div>
                )}

                {storyChapter === "sectors" && (
                  <div style={{ display: "flex", flexDirection: "column", gap: "20px" }}>
                    <div className="chapter-well-split">
                      <SectorAttribution review={activeReview} />
                      <MacroPulse review={activeReview} />
                    </div>
                    <ActionableMarketSetup review={activeReview} />
                  </div>
                )}

                {storyChapter === "audit" && (
                  <FlatAuditChapter
                    review={activeReview}
                    onOpenMemory={() => setCurrentView("lessons")}
                  />
                )}
              </section>
            )}

            {/* 5. Calm Empirical Track Record Strip */}
            <section className="stage-card track-pulse-card" aria-label="Empirical track record summary">
              <div className="track-pulse-grid">
                <button
                  type="button"
                  className="track-pulse-item"
                  onClick={() => setActiveKpiModal("hit_rate")}
                  title="Inspect Directional Hit Rate vs Naive Baselines"
                >
                  <div className="track-pulse-label">
                    <span>IHSG Hit Rate</span>
                    <span style={{ color: "var(--accent-brand)" }}>Details ↗</span>
                  </div>
                  <div className="track-pulse-val tnum">{dashboard.winRate}%</div>
                  <div className="track-pulse-sub tnum">{dashboard.wins} / {dashboard.evaluatedCount} sessions matched</div>
                </button>

                <button
                  type="button"
                  className="track-pulse-item"
                  onClick={() => setActiveKpiModal("accuracy")}
                  title="Inspect 50/30/20 Attribution & Brier Calibration"
                >
                  <div className="track-pulse-label">
                    <span>Composite · Brier</span>
                    <span style={{ color: "var(--accent-brand)" }}>Formula ↗</span>
                  </div>
                  <div className="track-pulse-val tnum">{dashboard.avgAccuracy}%</div>
                  <div className="track-pulse-sub tnum">Brier {brierDisplay} · 50/30/20 blend</div>
                </button>

                <button
                  type="button"
                  className="track-pulse-item"
                  onClick={() => setActiveKpiModal("sector")}
                  title="Inspect IDX-IC Sector Win Matrix"
                >
                  <div className="track-pulse-label">
                    <span>Sector Accuracy</span>
                    <span style={{ color: "var(--accent-brand)" }}>Matrix ↗</span>
                  </div>
                  <div className="track-pulse-val tnum">{dashboard.sectorHitRate}%</div>
                  <div className="track-pulse-sub tnum">{dashboard.totalSectorHits} / {dashboard.totalSectorChecks} scorable</div>
                </button>

                <button
                  type="button"
                  className="track-pulse-item"
                  onClick={() => setActiveKpiModal("memory")}
                  title="Inspect Learned & Quarantined Hygiene Rules"
                >
                  <div className="track-pulse-label">
                    <span>Hygiene Gate</span>
                    <span style={{ color: "var(--accent-brand)" }}>Audit ↗</span>
                  </div>
                  <div className="track-pulse-val tnum">{dashboard.totalLessons} valid</div>
                  <div className="track-pulse-sub tnum" style={{ color: "var(--warning-text)" }}>
                    {dashboard.quarantinedLessonsCount} blocked before prompt
                  </div>
                </button>
              </div>

              <div className="track-bench-row">
                <span className="text-xs tnum text-secondary">
                  Sample: <strong className="text-primary">n={dashboard.evaluatedCount}</strong> · 95% Wilson CI:{" "}
                  <strong className="text-primary">[{ciLower}%, {ciUpper}%]</strong>
                </span>

                <div className="chapters-tabs">
                  <button
                    type="button"
                    className={`chapter-tab-btn ${activeBenchTab === "trajectory" ? "active" : ""}`}
                    onClick={() => toggleBenchTab("trajectory")}
                  >
                    Equity Curve ({longPayoffLabel})
                  </button>
                  <button
                    type="button"
                    className={`chapter-tab-btn ${activeBenchTab === "baselines" ? "active" : ""}`}
                    onClick={() => toggleBenchTab("baselines")}
                  >
                    Naive Baselines
                  </button>
                  <button
                    type="button"
                    className={`chapter-tab-btn ${activeBenchTab === "calibration" ? "active" : ""}`}
                    onClick={() => toggleBenchTab("calibration")}
                  >
                    Calibration &amp; Brier
                  </button>
                </div>
              </div>
            </section>

            {/* 6. Airy Borderless Session Ledger */}
            <section className="stage-card ledger-card" aria-label="Session evaluation ledger">
              <header className="ledger-head">
                <div>
                  <h2 className="text-base font-semibold text-primary">Session ledger ({dashboard.reviews.length})</h2>
                  <p className="text-xs text-tertiary">Verified trading sessions · click row for details or load into stage</p>
                </div>
                <div className="chapters-tabs">
                  <button
                    type="button"
                    className={`chapter-tab-btn ${filter === "all" ? "active" : ""}`}
                    onClick={() => { setFilter("all"); setHistoryPage(1); }}
                  >
                    All ({dashboard.reviews.length})
                  </button>
                  <button
                    type="button"
                    className={`chapter-tab-btn ${filter === "matched" ? "active" : ""}`}
                    onClick={() => { setFilter("matched"); setHistoryPage(1); }}
                  >
                    Matched ({dashboard.wins})
                  </button>
                  <button
                    type="button"
                    className={`chapter-tab-btn ${filter === "missed" ? "active" : ""}`}
                    onClick={() => { setFilter("missed"); setHistoryPage(1); }}
                  >
                    Missed ({dashboard.evaluatedCount - dashboard.wins})
                  </button>
                </div>
              </header>

              <div className="desktop-table-wrapper" style={{ overflowX: "auto" }}>
                <table className="ledger-table">
                  <thead>
                    <tr>
                      <th style={{ textAlign: "left" }}>Date</th>
                      <th style={{ textAlign: "left" }}>06:55 Call</th>
                      <th style={{ textAlign: "left" }}>16:00 Close</th>
                      <th style={{ textAlign: "left" }}>Foreign Flow</th>
                      <th style={{ textAlign: "right" }}>Return</th>
                      <th style={{ textAlign: "right" }}>Sectors</th>
                      <th style={{ textAlign: "right" }}>Score</th>
                      <th style={{ textAlign: "right" }}>Verdict</th>
                    </tr>
                  </thead>
                  <tbody>
                    {paginatedReviews.map((review) => (
                      <HistoryRow
                        key={review.date}
                        review={review}
                        isSelected={activeReview?.date === review.date}
                        onSelectSession={(d) => setSelectedDate(d)}
                      />
                    ))}
                    {paginatedReviews.length === 0 && (
                      <tr>
                        <td colSpan="8" className="text-muted" style={{ textAlign: "center", padding: "24px 0" }}>
                          No sessions match the selected filter.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>

              <div className="mobile-cards-list">
                {paginatedReviews.map((review) => {
                  const isPending = Boolean(review.isPendingReview);
                  const vc = isPending ? "var(--warning-text)" : review.ihsg_correct ? "var(--matched-text)" : "var(--missed-text)";
                  return (
                    <div
                      key={review.date}
                      className={`mobile-history-card ${activeReview?.date === review.date ? "selected-session" : ""}`}
                      style={{ borderRadius: "14px" }}
                      onClick={() => {
                        setSelectedDate(review.date);
                        window.scrollTo({ top: 0, behavior: "smooth" });
                      }}
                    >
                      <div className="mobile-card-top">
                        <span className="tnum text-xs font-semibold">{formatHeaderDate(review.date)}</span>
                        <span className="ledger-status-inline" style={{ color: vc }}>
                          <span className="ledger-status-dot" aria-hidden="true" />
                          <span>{isPending ? "Live" : review.ihsg_correct ? "Matched" : "Missed"}</span>
                        </span>
                      </div>
                      <div className="mobile-card-comparison" style={{ borderRadius: "10px" }}>
                        <div className="mobile-card-col">
                          <span className="text-xs text-tertiary">Call:</span>
                          <strong style={{ fontSize: "12.5px" }}>{review.ihsg_predicted || "Neutral"}</strong>
                          {review.ihsg_confidence && <span className="tnum text-xs text-muted">{review.ihsg_confidence}%</span>}
                        </div>
                        <div className="mobile-card-col">
                          <span className="text-xs text-tertiary">Close:</span>
                          <strong style={{ fontSize: "12.5px" }}>{isPending ? "Pending" : review.ihsg_actual}</strong>
                          {!isPending && (
                            <span className={`tnum text-xs font-semibold ${Number(review.ihsg_actual_pct) >= 0 ? "text-matched" : "text-missed"}`}>
                              {formatPct(review.ihsg_actual_pct)}
                            </span>
                          )}
                        </div>
                      </div>
                      <div className="mobile-card-bottom tnum text-xs">
                        <span>Flow: {formatFlowLabel(review.foreign_flow_actual)}</span>
                        <span>Score: {formatNumber(review.accuracy_score)}%</span>
                      </div>
                    </div>
                  );
                })}
              </div>

              {filteredReviews.length > HISTORY_PAGE_SIZE && (
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    paddingTop: "10px",
                    flexWrap: "wrap",
                    gap: "10px",
                  }}
                >
                  <span className="tnum text-xs text-secondary">
                    Showing {(safeHistoryPage - 1) * HISTORY_PAGE_SIZE + 1}–{Math.min(safeHistoryPage * HISTORY_PAGE_SIZE, filteredReviews.length)} of {filteredReviews.length} sessions
                  </span>
                  <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                    <button
                      type="button"
                      className="scrubber-step-btn"
                      disabled={safeHistoryPage <= 1}
                      onClick={() => setHistoryPage((p) => Math.max(1, p - 1))}
                    >
                      ← Prev
                    </button>
                    <span className="tnum text-xs text-primary">
                      Page {safeHistoryPage} of {totalHistoryPages}
                    </span>
                    <button
                      type="button"
                      className="scrubber-step-btn"
                      disabled={safeHistoryPage >= totalHistoryPages}
                      onClick={() => setHistoryPage((p) => Math.min(totalHistoryPages, p + 1))}
                    >
                      Next →
                    </button>
                  </div>
                </div>
              )}
            </section>
          </>
        )}

        {currentView === "lessons" && (
          <LessonsDatabaseView theme={theme} toggleTheme={toggleTheme} embedded={true} />
        )}

        {currentView === "telemetry" && (
          <ExecutionTelemetryView theme={theme} toggleTheme={toggleTheme} embedded={true} />
        )}
      </main>

      {/* Floating Glass Bottom Dock (Fey / Arc Style) */}
      <div className="floating-dock-wrap">
        <nav className="floating-dock" aria-label="Primary Workspace Dock">
          <button
            type="button"
            className={`dock-btn ${currentView === "market" && activeBenchTab !== "trajectory" ? "active" : ""}`}
            onClick={() => {
              setCurrentView("market");
              setActiveBenchTab(null);
            }}
          >
            Stage
          </button>

          <button
            type="button"
            className={`dock-btn tnum ${currentView === "market" && activeBenchTab === "trajectory" ? "active" : ""}`}
            onClick={() => {
              setCurrentView("market");
              setActiveBenchTab((prev) => (prev === "trajectory" ? null : "trajectory"));
              window.scrollTo({ top: 0, behavior: "smooth" });
            }}
          >
            Payoff<span className="dock-extra"> ({longPayoffLabel})</span>
          </button>

          <button
            type="button"
            className={`dock-btn tnum ${currentView === "lessons" ? "active" : ""}`}
            onClick={() => setCurrentView("lessons")}
          >
            Memory<span className="dock-extra"> · {dashboard.totalLessons}</span>
          </button>

          <button
            type="button"
            className={`dock-btn ${currentView === "telemetry" ? "active" : ""}`}
            onClick={() => setCurrentView("telemetry")}
          >
            Telemetry
          </button>

          <button
            type="button"
            className="dock-btn dock-search-btn"
            onClick={() => setCmdOpen(true)}
            aria-label="Search sessions and actions"
            title="Search sessions and actions"
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
              <circle cx="11" cy="11" r="8" />
              <path d="m21 21-4.3-4.3" />
            </svg>
            <span className="dock-extra">Search</span>
          </button>
        </nav>
      </div>

      {/* Slide-out Sheets & Modals */}
      <SideSheet
        isOpen={briefModalOpen}
        onClose={() => setBriefModalOpen(false)}
        title={`Morning Brief — ${activeReview?.date}`}
        subtitle="Pre-Market Intelligence Document (06:55 WIB)"
        tag="Markdown"
        maxWidth="760px"
      >
        {briefLoading ? (
          <div style={{ padding: "24px 16px" }}>
            <InlineStageLoader label="Retrieving 06:55 WIB morning brief..." />
          </div>
        ) : (
          <article className="markdown-document-body" style={{ lineHeight: 1.6, fontSize: "13.5px", padding: "16px 20px" }}>
            <RenderBriefMarkdown markdown={briefMarkdown} sources={briefSources} />
          </article>
        )}
      </SideSheet>

      <SideSheet
        isOpen={pipelineStatusOpen}
        onClose={() => setPipelineStatusOpen(false)}
        title="Pipeline Status"
        subtitle="Automated Cloud Cron Cadence & Provenance Health"
        tag="Status"
        maxWidth="720px"
      >
        <PipelineStatusView
          onClose={() => setPipelineStatusOpen(false)}
          stats={data?.stats}
          pipelineHealth={data?.pipelineHealth}
          reviews={dashboard.reviews}
          status={marketStatus}
          latestDate={dashboard.latest?.date}
        />
      </SideSheet>

      <SideSheet
        isOpen={lineageOpen}
        onClose={() => setLineageOpen(false)}
        title="Data Lineage & Provenance"
        subtitle="Cryptographic Lock Verification, OHLC Geometry & Source Audit"
        tag="Lineage"
        maxWidth="780px"
      >
        <DataLineageView
          onClose={() => setLineageOpen(false)}
          review={activeReview}
          activeReview={activeReview}
          stats={data?.stats}
        />
      </SideSheet>

      <SideSheet
        isOpen={methodologyOpen}
        onClose={() => setMethodologyOpen(false)}
        title="Methodology & Scoring Guide"
        subtitle="50/30/20 Scoring Engine, Shrinkage Calibration & 5-Stage Hygiene Gate"
        tag="Guide"
        maxWidth="780px"
      >
        <MethodologyView
          onClose={() => setMethodologyOpen(false)}
          historyRescoredAt={data?.stats?.historyRescoredAt}
          nexusStats={data?.nexusStats}
        />
      </SideSheet>

      <KpiDetailModal
        isOpen={Boolean(activeKpiModal)}
        onClose={() => setActiveKpiModal(null)}
        type={activeKpiModal}
        dashboard={dashboard}
        data={data}
        onSelectDate={(date) => {
          setSelectedDate(date);
          setActiveKpiModal(null);
        }}
        onSwitchView={(view) => {
          setCurrentView(view);
          setActiveKpiModal(null);
        }}
      />

      <CommandPalette
        isOpen={cmdOpen}
        onClose={() => setCmdOpen(false)}
        reviews={dashboard.reviews}
        onSelectSession={(date) => {
          setCurrentView("market");
          setSelectedDate(date);
        }}
        onSelectView={(view) => setCurrentView(view)}
        theme={theme}
        onToggleTheme={toggleTheme}
        onOpenPayoff={() => {
          setCurrentView("market");
          setActiveBenchTab("trajectory");
        }}
        onOpenDrawer={(kind) => {
          if (kind === "lineage") setLineageOpen(true);
          else if (kind === "status") setPipelineStatusOpen(true);
          else if (kind === "methodology") setMethodologyOpen(true);
        }}
        formatHeaderDate={formatHeaderDate}
        formatPct={formatPct}
      />
    </div>
  );
}
