import { NextResponse } from 'next/server.js';
import fs from 'fs';
import path from 'path';
import { getRunsDirectory } from '../../../lib/nexusData.js';

function getTodayWibDateKey() {
  return new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Jakarta' });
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
    const telemetryPath = path.join(runsDir, 'global', 'telemetry.json');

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
    const sessions = Array.isArray(telemetry.sessions)
      ? telemetry.sessions.map((s) => ({ ...s, query: defaultTaskQuery(s) }))
      : [];
    const todayWib = getTodayWibDateKey();
    const runsToday = sessions.filter((s) => String(s.timestamp || '').startsWith(todayWib)).length;
    const rawStats = telemetry.stats || {};

    return NextResponse.json({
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
  } catch (error) {
    console.error('Telemetry API Error:', error);
    return NextResponse.json(
      {
        success: false,
        error: error.message,
        isAvailable: false,
      },
      { status: 500 }
    );
  }
}
