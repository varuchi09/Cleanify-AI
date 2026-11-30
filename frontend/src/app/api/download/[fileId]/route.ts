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
    const format = searchParams.get('format') || 'csv';

    const response = await fetch(`${BACKEND_URL}/api/v1/download/${fileId}?format=${format}`, {
      method: 'GET',
    });

    if (!response.ok) {
      const data = await response.json();
      return NextResponse.json(data, { status: response.status });
    }

    const content = await response.arrayBuffer();
    const contentType = format === 'json' ? 'application/json' : 'text/csv';
    const filename = format === 'json' ? 'cleaned_data.json' : 'cleaned_data.csv';

    return new NextResponse(content, {
      status: 200,
      headers: {
        'Content-Type': contentType,
        'Content-Disposition': `attachment; filename="${filename}"`,
      },
    });
  } catch (error) {
    console.error('Download proxy error:', error);
    return NextResponse.json(
      { detail: 'Failed to download file' },
      { status: 500 }
    );
  }
}