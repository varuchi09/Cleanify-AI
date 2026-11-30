import { NextRequest, NextResponse } from 'next/server';

export const dynamic = 'force-dynamic';

export async function GET(request: NextRequest) {
  const BACKEND_URL = process.env.BACKEND_URL;

  if (!BACKEND_URL) {
    return NextResponse.json(
      { detail: 'Backend service not configured' },
      { status: 503 }
    );
  }

  try {
    const response = await fetch(`${BACKEND_URL}/api/v1/health`, {
      method: 'GET',
    });

    const data = await response.json();

    if (!response.ok) {
      return NextResponse.json(data, { status: response.status });
    }

    return NextResponse.json(data);
  } catch (error) {
    console.error('Health proxy error:', error);
    return NextResponse.json(
      { status: 'unhealthy', version: '1.0.0', error: 'Backend unavailable' },
      { status: 503 }
    );
  }
}