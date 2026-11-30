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

    const response = await fetch(`${BACKEND_URL}/api/v1/analyze/${fileId}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
    });

    const data = await response.json();

    if (!response.ok) {
      return NextResponse.json(data, { status: response.status });
    }

    return NextResponse.json(data);
  } catch (error) {
    console.error('Analyze proxy error:', error);
    return NextResponse.json(
      { detail: 'Failed to analyze file' },
      { status: 500 }
    );
  }
}