import { NextRequest, NextResponse } from 'next/server';

// Synthetic-corruption benchmark (train/eval) takes ~15s
export const maxDuration = 60;

export async function POST(request: NextRequest) {
  const BACKEND_URL = process.env.BACKEND_URL;

  if (!BACKEND_URL) {
    return NextResponse.json(
      { detail: 'Backend service not configured' },
      { status: 503 }
    );
  }

  try {
    const response = await fetch(`${BACKEND_URL}/api/v1/evaluate`, {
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
    console.error('Evaluate proxy error:', error);
    return NextResponse.json(
      { detail: 'Failed to run evaluation' },
      { status: 500 }
    );
  }
}
