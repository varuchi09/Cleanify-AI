import { NextRequest, NextResponse } from 'next/server';

export async function GET(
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
    const { searchParams } = new URL(request.url);
    const rows = searchParams.get('rows') || '10';

    const response = await fetch(`${BACKEND_URL}/api/v1/preview/${fileId}?rows=${rows}`, {
      method: 'GET',
    });

    const data = await response.json();

    if (!response.ok) {
      return NextResponse.json(data, { status: response.status });
    }

    return NextResponse.json(data);
  } catch (error) {
    console.error('Preview proxy error:', error);
    return NextResponse.json(
      { detail: 'Failed to get preview' },
      { status: 500 }
    );
  }
}