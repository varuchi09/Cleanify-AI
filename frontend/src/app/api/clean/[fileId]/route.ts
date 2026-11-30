import { NextRequest, NextResponse } from 'next/server';

export async function POST(
  request: NextRequest,
  { params }: { params: Promise<{ fileId: string }> }
) {
  const BACKEND_URL = process.env.BACKEND_URL;

  if (!BACKEND_URL) {
    return NextResponse.json(
      { detail: 'Backend service not configured' },
      { status: 503 }
    );
  }

  try {
    const { fileId } = await params;
    const body = await request.json();

    const response = await fetch(`${BACKEND_URL}/api/v1/clean/${fileId}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(body),
    });

    const data = await response.json();

    if (!response.ok) {
      return NextResponse.json(data, { status: response.status });
    }

    return NextResponse.json(data);
  } catch (error) {
    console.error('Clean proxy error:', error);
    return NextResponse.json(
      { detail: 'Failed to clean file' },
      { status: 500 }
    );
  }
}