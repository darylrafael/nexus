import { NextResponse } from 'next/server';
import fs from 'fs';
import path from 'path';
import { getRunsDirectory, checkRunDirProvenance } from '@/lib/nexusData';

export async function GET(request, context) {
  try {
    const params = await context.params;
    const date = params?.date;

    if (!date || !/^\d{4}-\d{2}-\d{2}$/.test(date)) {
      return NextResponse.json(
        { success: false, error: 'Invalid date parameter. Required format: YYYY-MM-DD' },
        { status: 400 }
      );
    }

    const url = new URL(request.url);
    const demoParam = url.searchParams.get('demo');
    const isDemo = demoParam === 'true' || (demoParam !== 'false' && process.env.NEXUS_DEMO_MODE === 'true');
    const runsDir = getRunsDirectory(isDemo);

    const runDir = path.join(runsDir, date);
    if (!isDemo && checkRunDirProvenance(runDir).isMock) {
      return NextResponse.json(
        {
          success: false,
          error: `Morning brief document rejected by provenance hygiene for date ${date}`,
          date
        },
        { status: 404 }
      );
    }
    const briefPath = path.join(runDir, 'morning_brief.md');

    if (!fs.existsSync(briefPath)) {
      return NextResponse.json(
        { 
          success: false, 
          error: `Morning brief document not found for date ${date}`,
          date 
        },
        { status: 404 }
      );
    }

    const markdown = fs.readFileSync(briefPath, 'utf8');
    const sourcesPath = path.join(runsDir, date, 'sources.json');
    let sources = {};
    if (fs.existsSync(sourcesPath)) {
      try {
        sources = JSON.parse(fs.readFileSync(sourcesPath, 'utf8'));
      } catch (e) {}
    }

    const response = NextResponse.json({
      success: true,
      date,
      markdown,
      sources
    });
    response.headers.set('Cache-Control', 'public, s-maxage=60, stale-while-revalidate=300');
    return response;

  } catch (error) {
    console.error('Brief API Error:', error);
    return NextResponse.json(
      { success: false, error: error.message },
      { status: 500 }
    );
  }
}
