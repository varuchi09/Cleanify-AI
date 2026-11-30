import { NextRequest, NextResponse } from 'next/server';

// LLM explanations on free-tier models can take >60s (queue + reasoning)
export const maxDuration = 150;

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

    const response = await fetch(`${BACKEND_URL}/api/v1/explain/${fileId}`, {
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
    console.error('Explain proxy error:', error);
    return NextResponse.json(
      { detail: 'Failed to generate explanations' },
      { status: 500 }
    );
  }
}
