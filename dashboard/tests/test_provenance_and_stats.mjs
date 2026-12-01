import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { isMockProvenance, checkRunDirProvenance } from '../src/lib/nexusData.js';
import { buildRunsIndex, syncRunsDirectory } from '../scripts/sync-runs.mjs';
import { GET } from '../src/app/api/stats/route.js';
import { GET as GET_MEMORY } from '../src/app/api/memory/route.js';
import { GET as GET_TELEMETRY } from '../src/app/api/telemetry/route.js';

test('isMockProvenance detects mock and synthetic sources across artifact fields', () => {
  const mockActuals = {
    date: '2026-10-16',
    data_quality: {
      fields: {
        ihsg: { source: 'mock_yfinance', confidence: 'high' },
        usdidr: { source: 'mock_fx' },
      },
    },
  };
  const r1 = isMockProvenance(mockActuals);
  assert.equal(r1.isMock, true);
  assert.ok(r1.reasons.some((r) => r.includes('mock_yfinance')));

  const mockPred = {
    date: '2026-10-16',
    evidence_ids: ['src_mock_1'],
  };
  const r2 = isMockProvenance(mockPred);
  assert.equal(r2.isMock, true);

  const genuine = {
    date: '2026-10-07',
    ihsg_source: 'yfinance',
    data_quality: { ohlc_valid: true, flow_verified: true },
  };
  const r3 = isMockProvenance(genuine);
  assert.equal(r3.isMock, false);
});

test('syncRunsDirectory and buildRunsIndex reject mock run directories', () => {
  const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'nexus-sync-test-'));
  try {
    const srcRuns = path.join(tmpRoot, 'src_runs');
    const dstRuns = path.join(tmpRoot, 'dst_runs');

    // Genuine run
    const genDir = path.join(srcRuns, '2026-10-08');
    fs.mkdirSync(genDir, { recursive: true });
    fs.writeFileSync(
      path.join(genDir, 'morning_prediction.json'),
      JSON.stringify({ date: '2026-10-08', ihsg_signal: 'Bullish', ihsg_confidence: 70 }),
      'utf8'
    );

    // Mock run
    const mockDir = path.join(srcRuns, '2026-10-16');
    fs.mkdirSync(mockDir, { recursive: true });
    fs.writeFileSync(
      path.join(mockDir, 'evening_actuals.json'),
      JSON.stringify({
        date: '2026-10-16',
        ihsg_close: 7230.0,
        data_quality: { fields: { ihsg: { source: 'mock_yfinance' } } },
      }),
      'utf8'
    );
    fs.writeFileSync(
      path.join(mockDir, 'evening_review.json'),
      JSON.stringify({ date: '2026-10-16', ihsg_predicted: 'Bullish', ihsg_actual: 'Bearish', ihsg_correct: false }),
      'utf8'
    );

    assert.equal(checkRunDirProvenance(genDir).isMock, false);
    assert.equal(checkRunDirProvenance(mockDir).isMock, true);

    // buildRunsIndex on srcRuns rejects 2026-10-16
    const srcIndex = buildRunsIndex(srcRuns);
    assert.deepEqual(srcIndex.all_dates, ['2026-10-08']);
    assert.equal(srcIndex.latest_date, '2026-10-08');
    assert.equal(srcIndex.rejected_mock_dates.length, 1);
    assert.equal(srcIndex.rejected_mock_dates[0].date, '2026-10-16');

    // syncRunsDirectory skips copying 2026-10-16 to dstRuns
    const syncRes = syncRunsDirectory(srcRuns, dstRuns);
    assert.equal(syncRes.rejectedMock.length, 1);
    assert.equal(fs.existsSync(path.join(dstRuns, '2026-10-08')), true);
    assert.equal(fs.existsSync(path.join(dstRuns, '2026-10-16')), false);
  } finally {
    fs.rmSync(tmpRoot, { recursive: true, force: true });
  }
});

test('/api/stats rejects mock artifacts, surfaces mockDataDetected, and computes holiday-aware staleness', async () => {
  const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'nexus-api-test-'));
  const origRunsDir = process.env.NEXUS_RUNS_DIR;
  const origHolidaysPath = process.env.NEXUS_HOLIDAYS_PATH;

  try {
    const runsDir = path.join(tmpRoot, 'runs');
    fs.mkdirSync(runsDir, { recursive: true });

    // Custom holiday calendar with 2026-10-12 as a statutory holiday
    const holidaysFile = path.join(tmpRoot, 'idx_holidays.json');
    fs.writeFileSync(
      holidaysFile,
      JSON.stringify({
        holidays: {
          '2026': [{ date: '2026-10-12', name: 'Test Exchange Holiday' }],
        },
      }),
      'utf8'
    );

    // Genuine run on 2026-10-08
    const genDir = path.join(runsDir, '2026-10-08');
    fs.mkdirSync(genDir, { recursive: true });
    fs.writeFileSync(
      path.join(genDir, 'morning_prediction.json'),
      JSON.stringify({
        date: '2026-10-08',
        ihsg_signal: 'Bullish',
        ihsg_confidence: 80,
        lock_status: 'retroactive',
        hash_computed_at: '2026-10-15',
      }),
      'utf8'
    );

    // Contaminated mock run on 2026-10-16
    const mockDir = path.join(runsDir, '2026-10-16');
    fs.mkdirSync(mockDir, { recursive: true });
    fs.writeFileSync(
      path.join(mockDir, 'evening_actuals.json'),
      JSON.stringify({
        date: '2026-10-16',
        ihsg_close: 7230.0,
        data_quality: { fields: { ihsg: { source: 'mock_yfinance' } } },
      }),
      'utf8'
    );
    fs.writeFileSync(
      path.join(mockDir, 'evening_review.json'),
      JSON.stringify({
        date: '2026-10-16',
        ihsg_predicted: 'Bullish',
        ihsg_actual: 'Bearish',
        ihsg_correct: false,
      }),
      'utf8'
    );

    process.env.NEXUS_RUNS_DIR = runsDir;
    process.env.NEXUS_HOLIDAYS_PATH = holidaysFile;

    const req = new Request('http://localhost:3002/api/stats?today=2026-10-16');
    const res = await GET(req);
    const json = await res.json();

    assert.equal(json.success, true);
    // Mock date 2026-10-16 must be excluded from reviews and latestDate
    assert.equal(json.reviews.length, 1);
    assert.equal(json.reviews[0].date, '2026-10-08');
    assert.equal(json.pipelineHealth.latestDate, '2026-10-08');

    // Provenance guard banner metadata must be set
    assert.equal(json.pipelineHealth.mockDataDetected, true);
    assert.equal(json.pipelineHealth.detectedMockRuns.length, 1);
    assert.equal(json.pipelineHealth.detectedMockRuns[0].date, '2026-10-16');

    // Between 2026-10-08 (Thu) and 2026-10-16 (Fri):
    // Weekdays are Oct 9 (Fri), Oct 12 (Mon - holiday!), Oct 13 (Tue), Oct 14 (Wed), Oct 15 (Thu), Oct 16 (Fri)
    // Total trading days = 5 (6 weekdays minus 1 holiday on Oct 12)
    assert.equal(json.pipelineHealth.tradingDaysSinceLatest, 5);
    assert.equal(json.pipelineHealth.isStale, true);
  } finally {
    if (origRunsDir === undefined) delete process.env.NEXUS_RUNS_DIR;
    else process.env.NEXUS_RUNS_DIR = origRunsDir;
    if (origHolidaysPath === undefined) delete process.env.NEXUS_HOLIDAYS_PATH;
    else process.env.NEXUS_HOLIDAYS_PATH = origHolidaysPath;
    fs.rmSync(tmpRoot, { recursive: true, force: true });
  }
});

// Invariant-based: the real corpus grows every trading day (Actions appends runs),
// so this test must not pin a specific latest date or sample size.
test('Phase 3.5: real runs/ corpus returns genuine sessions, consistent stats, and zero mock dates', async () => {
  const req = new Request('http://localhost:3002/api/stats');
  const res = await GET(req);
  const json = await res.json();

  assert.equal(json.success, true);
  assert.equal(json.pipelineHealth.mockDataDetected, false);

  const latest = json.pipelineHealth.latestDate;
  assert.match(latest, /^\d{4}-\d{2}-\d{2}$/);
  assert.ok(latest >= '2026-10-19', `corpus regressed: latest session ${latest} < 2026-10-19`);
  assert.equal(json.reviews[0].date, latest, 'newest review must match pipeline latestDate');
  assert.ok(json.pipelineHealth.tradingDaysSinceLatest >= 0);

  // Reviews must be sorted newest-first with unique dates.
  const dates = json.reviews.map((r) => r.date);
  assert.deepEqual([...dates].sort().reverse(), dates);
  assert.equal(new Set(dates).size, dates.length);

  const s = json.nexusStats;
  assert.ok(s.sample_size_n >= 20, `sample size shrank to ${s.sample_size_n}`);
  assert.ok(s.direction_scorable_sessions <= s.sample_size_n);
  assert.ok(s.direction_accuracy_pct >= 0 && s.direction_accuracy_pct <= 100);
  assert.ok(s.calibration.brier_score >= 0 && s.calibration.brier_score <= 1);
  assert.ok(s.calibration.calibrated_confidence_pct >= 0 && s.calibration.calibrated_confidence_pct <= 100);
});
test('/api/memory active/hypothesis/superseded counts match /api/stats nexus_stats.json', async () => {
  const statsRes = await GET(new Request('http://localhost:3002/api/stats'));
  const statsJson = await statsRes.json();
  const memRes = await GET_MEMORY(new Request('http://localhost:3002/api/memory'));
  const memJson = await memRes.json();

  assert.equal(statsJson.success, true);
  assert.equal(memJson.success, true);
  assert.equal(memJson.stats.activeHeuristics, statsJson.stats.activeHeuristicsCount);
  assert.equal(memJson.heuristics.length, memJson.stats.totalLessons);
});

test('/api/stats does not fabricate hash_computed_at, ICE Dec 26 futures label, or out-of-bounds web prices', async () => {
  const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'nexus-stats-bounds-'));
  const origRunsDir = process.env.NEXUS_RUNS_DIR;
  try {
    const runsDir = path.join(tmpRoot, 'runs');
    const predOnlyDir = path.join(runsDir, '2026-10-09');
    const revDir = path.join(runsDir, '2026-10-08');
    fs.mkdirSync(predOnlyDir, { recursive: true });
    fs.mkdirSync(revDir, { recursive: true });

    // Morning-only prediction missing hash_computed_at must remain null (never "2026-10-15")
    fs.writeFileSync(
      path.join(predOnlyDir, 'morning_prediction.json'),
      JSON.stringify({
        date: '2026-10-09',
        ihsg_signal: 'Neutral',
        ihsg_confidence: 65,
        lock_status: 'retroactive',
      }),
      'utf8'
    );

    // Reviewed session with tavily_web coal containing YoY 45% and out-of-bounds $900 YTD
    fs.writeFileSync(
      path.join(revDir, 'morning_prediction.json'),
      JSON.stringify({
        date: '2026-10-08',
        ihsg_signal: 'Bullish',
        ihsg_confidence: 70,
        lock_status: 'locked_pre_open',
        hash_computed_at: '2026-10-08',
      }),
      'utf8'
    );
    fs.writeFileSync(
      path.join(revDir, 'evening_actuals.json'),
      JSON.stringify({
        date: '2026-10-08',
        ihsg_close: 7300.0,
        commodities: {
          'Coal (Newcastle)': {
            name: 'Coal (Newcastle)',
            source: 'tavily_web',
            raw: 'Coal climbed 45% YoY YTD towards $900 peak earlier. Newcastle Coal settled at $142.50 today.',
          },
        },
        data_quality: { fields: { ihsg: { source: 'yfinance' } } },
      }),
      'utf8'
    );
    fs.writeFileSync(
      path.join(revDir, 'evening_review.json'),
      JSON.stringify({
        date: '2026-10-08',
        ihsg_predicted: 'Bullish',
        ihsg_actual: 'Bullish',
        ihsg_correct: true,
      }),
      'utf8'
    );

    process.env.NEXUS_RUNS_DIR = runsDir;
    const res = await GET(new Request('http://localhost:3002/api/stats?today=2026-10-09'));
    const json = await res.json();

    assert.equal(json.success, true);
    const pendingRow = json.reviews.find((r) => r.date === '2026-10-09');
    assert.ok(pendingRow);
    assert.equal(pendingRow.hash_computed_at, null);

    const revRow = json.reviews.find((r) => r.date === '2026-10-08');
    assert.ok(revRow);
    const coal = revRow.actual_commodities['Coal (Newcastle)'];
    assert.equal(coal.benchmark_label, 'Newcastle Thermal Coal (Web Ref)');
    assert.equal(coal.price, 142.5);
    assert.equal(coal.change_pct, null);
  } finally {
    if (origRunsDir === undefined) delete process.env.NEXUS_RUNS_DIR;
    else process.env.NEXUS_RUNS_DIR = origRunsDir;
    fs.rmSync(tmpRoot, { recursive: true, force: true });
  }
});
test('/api/memory rawBlindSpotsCount equals sum of cluster counts and /api/telemetry computes dynamic runsToday', async () => {
  const memRes = await GET_MEMORY(new Request('http://localhost:3002/api/memory'));
  const memJson = await memRes.json();
  assert.equal(memJson.success, true);
  const clusterSum = (memJson.blindSpots || []).reduce((acc, c) => acc + Number(c.count || 0), 0);
  assert.equal(memJson.stats.rawBlindSpotsCount, clusterSum);

  const telRes = await GET_TELEMETRY();
  const telJson = await telRes.json();
  assert.equal(telJson.success, true);
  const todayWib = new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Jakarta' });
  const expectedLiveRunsToday = (telJson.sessions || []).filter((s) =>
    String(s.timestamp || '').startsWith(todayWib)
  ).length;
  assert.equal(telJson.stats.runsToday, expectedLiveRunsToday);
  for (const s of telJson.sessions || []) {
    assert.ok(s.query && s.query.trim().length > 0);
  }

  // Verify /api/telemetry recomputes runsToday dynamically for Asia/Jakarta rather than trusting stale JSON stats
  const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'nexus-telemetry-test-'));
  const origRunsDir = process.env.NEXUS_RUNS_DIR;
  try {
    const globalDir = path.join(tmpRoot, 'global');
    fs.mkdirSync(globalDir, { recursive: true });
    fs.writeFileSync(
      path.join(globalDir, 'telemetry.json'),
      JSON.stringify({
        stats: { totalRuns: 2, successfulRuns: 2, failedRuns: 0, successRate: '100.0', avgDurationMs: 1200, runsToday: 99 },
        agentBreakdown: [],
        sessions: [
          { id: 'r1', agent: 'market_agent', timestamp: `${todayWib}T07:00:00+07:00`, status: 'success' },
          { id: 'r2', agent: 'evening_reviewer', timestamp: '2026-01-01T20:00:00+07:00', status: 'success' },
        ],
      })
    );
    process.env.NEXUS_RUNS_DIR = tmpRoot;
    const fixtureRes = await GET_TELEMETRY();
    const fixtureJson = await fixtureRes.json();
    assert.equal(fixtureJson.success, true);
    assert.equal(fixtureJson.stats.runsToday, 1);
  } finally {
    if (origRunsDir === undefined) delete process.env.NEXUS_RUNS_DIR;
    else process.env.NEXUS_RUNS_DIR = origRunsDir;
    fs.rmSync(tmpRoot, { recursive: true, force: true });
  }
});

test('Factual integrity guards sanitize stored commodity outliers, Yahoo FX glitch pct, and midday turnover flow', async () => {
  const res = await GET(new Request('http://localhost:3002/api/stats'));
  const json = await res.json();
  assert.equal(json.success, true);

  const byDate = new Map((json.reviews || []).map((r) => [r.date, r]));

  // Out-of-bounds / wrong-metal / non-daily web commodity noise must not leak to UI
  const rNov19 = byDate.get('2026-11-19');
  assert.ok(rNov19?.actual_commodities?.['Coal (Newcastle)']);
  assert.equal(rNov19.actual_commodities['Coal (Newcastle)'].price, 143.15);
  const rNov16 = byDate.get('2026-11-16');
  if (rNov16?.actual_commodities?.CPO) {
    assert.equal(rNov16.actual_commodities.CPO.price, null);
  }
  const rNov24 = byDate.get('2026-11-24');
  if (rNov24?.actual_commodities?.CPO) {
    assert.equal(rNov24.actual_commodities.CPO.change_pct, null);
  }
  const rNov03 = byDate.get('2026-11-03');
  if (rNov03?.actual_commodities?.['Coal (Newcastle)']) {
    assert.equal(rNov03.actual_commodities['Coal (Newcastle)'].change_pct, null);
  }
  const rNov04 = byDate.get('2026-11-04');
  if (rNov04?.actual_commodities?.['Nickel (LME)']) {
    assert.equal(rNov04.actual_commodities['Nickel (LME)'].price, null);
  }

  // 2026-11-30: normalized FX spot move (0.492 instead of Yahoo 3.823 glitch) & midday 6.14T flow rejected
  const rNov30 = byDate.get('2026-11-30');
  assert.ok(rNov30);
  assert.equal(rNov30.usdidr_change_pct, 0.492);
  assert.equal(rNov30.usdidr_change_source, 'consecutive_spot_close');
  assert.equal(rNov30.foreign_flow_actual, 'Unknown');
  assert.equal(rNov30.data_quality?.flow_verified, false);

  const rNov09 = byDate.get('2026-11-09');
  assert.ok(rNov09);
  assert.equal(rNov09.foreign_flow_actual, 'Unknown');
  assert.equal(rNov09.data_quality?.flow_verified, false);

  // Pending session must cite its prior close reference date explicitly
  const pendingRow = (json.reviews || []).find((r) => r.isPendingReview);
  if (pendingRow) {
    assert.ok(pendingRow.previous_close_date, 'Pending review must specify previous_close_date');
  }
});
