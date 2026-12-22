import { NextResponse } from 'next/server.js';
import fs from 'fs';
import path from 'path';
import { getRunsDirectory } from '../../../lib/nexusData.js';

function getTodayWibDateKey() {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Jakarta' }).format(new Date());
}

function getSessionWibDateKey(timestamp) {
  if (!timestamp) return '';
  const raw = String(timestamp).trim();
  const parsed = new Date(raw);
  if (!Number.isNaN(parsed.getTime()) && (raw.endsWith('Z') || /[+-]\d{2}:?\d{2}$/.test(raw))) {
    return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Jakarta' }).format(parsed);
  }
  return raw.slice(0, 10);
}

function defaultTaskQuery(session) {
  if (session?.query && String(session.query).trim()) return session.query;
  const agent = String(session?.agent || '').toLowerCase();
  if (agent === 'market_agent') return 'Daily Pre-Market IHSG Brief (06:55 WIB)';
  if (agent === 'evening_reviewer') return 'Post-Market Audit & RCA (20:00 WIB)';
  if (agent) return `Scheduled execution (${session.agent})`;
  return 'Scheduled autonomous trigger';
}

export async function GET() {
  try {
    const runsDir = getRunsDirectory(false);
    const telemetryPath = path.join(/*turbopackIgnore: true*/ runsDir, 'global', 'telemetry.json');

    if (!fs.existsSync(telemetryPath)) {
      return NextResponse.json({
        success: true,
        isAvailable: false,
        stats: {
          totalRuns: 0,
          successfulRuns: 0,
          failedRuns: 0,
          successRate: '0.0',
          avgDurationMs: 0,
          runsToday: 0,
        },
        agentBreakdown: [],
        sessions: [],
      });
    }

    const content = fs.readFileSync(telemetryPath, 'utf8');
    const telemetry = JSON.parse(content);
    const rawSessions = Array.isArray(telemetry.sessions) ? telemetry.sessions : [];
    const seenIds = new Set();
    let hasDuplicateIds = false;
    for (const s of rawSessions) {
      if (s?.id != null && seenIds.has(s.id)) {
        hasDuplicateIds = true;
        break;
      }
      if (s?.id != null) seenIds.add(s.id);
    }
    const sessions = rawSessions.map((s, idx) => ({
      ...s,
      raw_id: s?.id ?? null,
      id: hasDuplicateIds ? (rawSessions.length - idx) : (s?.id ?? (rawSessions.length - idx)),
      query: defaultTaskQuery(s),
    }));
    const todayWib = getTodayWibDateKey();
    const runsToday = sessions.filter((s) => getSessionWibDateKey(s.timestamp) === todayWib).length;
    const rawStats = telemetry.stats || {};

    const response = NextResponse.json({
      success: true,
      isAvailable: true,
      stats: {
        totalRuns: rawStats.totalRuns ?? sessions.length,
        successfulRuns: rawStats.successfulRuns ?? 0,
        failedRuns: rawStats.failedRuns ?? 0,
        successRate: rawStats.successRate ?? '0.0',
        avgDurationMs: rawStats.avgDurationMs ?? 0,
        runsToday,
      },
      agentBreakdown: telemetry.agentBreakdown || [],
      sessions,
    });
    response.headers.set('Cache-Control', 'public, s-maxage=60, stale-while-revalidate=300');
    return response;
  } catch (error) {
    console.error('Telemetry API Error:', error);
    return NextResponse.json(
      {
        success: false,
        error: 'Internal telemetry feed error',
        isAvailable: false,
      },
      { status: 500 }
    );
  }
}
