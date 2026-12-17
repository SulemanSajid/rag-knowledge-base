import { NextRequest, NextResponse } from "next/server";

const BACKEND_URL =
  process.env.BACKEND_API_URL?.replace(/\/$/, "") || "http://localhost:8000";
const BACKEND_API_KEY = process.env.BACKEND_API_KEY?.trim() || "";
const ALLOWED_PREFIXES = new Set([
  "documents",
  "query",
  "health",
  "metrics",
]);

interface RouteContext {
  params: Promise<{ path: string[] }>;
}

function backendPath(path: string[]): string | null {
  if (path.length === 0 || !ALLOWED_PREFIXES.has(path[0])) {
    return null;
  }
  return `/${path.map(encodeURIComponent).join("/")}`;
}

function proxyHeaders(request: NextRequest): Headers {
  const headers = new Headers();
  const contentType = request.headers.get("content-type");
  if (contentType) {
    headers.set("content-type", contentType);
  }
  if (BACKEND_API_KEY) {
    headers.set("X-API-Key", BACKEND_API_KEY);
  }
  return headers;
}

async function proxy(
  request: NextRequest,
  context: RouteContext,
): Promise<NextResponse> {
  const { path } = await context.params;
  const targetPath = backendPath(path);
  if (!targetPath) {
    return NextResponse.json(
      { detail: "Unsupported backend proxy path" },
      { status: 404 },
    );
  }

  const query = request.nextUrl.search;
  let body: ArrayBuffer | undefined;
  if (request.method !== "GET" && request.method !== "HEAD") {
    body = await request.arrayBuffer();
  }

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 30_000);

  try {
    const response = await fetch(`${BACKEND_URL}${targetPath}${query}`, {
      method: request.method,
      headers: proxyHeaders(request),
      body,
      signal: controller.signal,
      cache: "no-store",
    });
    if (response.status === 204) {
      return new NextResponse(null, { status: 204 });
    }
    const responseBody = await response.arrayBuffer();
    const headers = new Headers();
    const contentType = response.headers.get("content-type");
    if (contentType) {
      headers.set("content-type", contentType);
    }
    return new NextResponse(responseBody, {
      status: response.status,
      headers,
    });
  } catch (error) {
    if (error instanceof Error && error.name === "AbortError") {
      return NextResponse.json(
        { detail: "The backend request timed out" },
        { status: 504 },
      );
    }
    return NextResponse.json(
      { detail: "Unable to reach the FastAPI backend" },
      { status: 502 },
    );
  } finally {
    clearTimeout(timeout);
  }
}

export function GET(request: NextRequest, context: RouteContext) {
  return proxy(request, context);
}

export function POST(request: NextRequest, context: RouteContext) {
  return proxy(request, context);
}

export function DELETE(request: NextRequest, context: RouteContext) {
  return proxy(request, context);
}
