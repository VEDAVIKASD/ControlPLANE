import { NextRequest, NextResponse } from "next/server";

import { issueReceipt, receiptCookie, receiptLifetime, receiptPath } from "@/lib/receipt-access";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const ALLOWED_TENANTS = new Set(["customer_support", "internal_copilot", "regulated_agent"]);
const MAX_BODY_BYTES = 32_000;

function gatewayUrl(): string | null {
  const configured = (process.env.GATEWAY_INTERNAL_URL || (process.env.VERCEL_ENV === "preview" ? undefined : process.env.CONTROLPLANE_GATEWAY_URL))?.trim();
  if (!configured) return null;
  try {
    const url = new URL(configured);
    const local = process.env.NODE_ENV === "development" && ["localhost", "127.0.0.1"].includes(url.hostname);
    if (url.username || url.password || url.search || url.hash || url.pathname !== "/") return null;
    if (url.protocol !== "https:" && !(local && url.protocol === "http:")) return null;
    return url.toString().replace(/\/$/, "");
  } catch {
    return null;
  }
}

export async function POST(request: NextRequest) {
  const baseUrl = gatewayUrl();
  if (!baseUrl) {
    return NextResponse.json(
      { detail: "Live playground is not configured. Set CONTROLPLANE_GATEWAY_URL to the HTTPS base URL of the deployed gateway." },
      { status: 503 },
    );
  }

  const tenant = request.headers.get("x-controlplane-tenant") ?? "customer_support";
  if (!ALLOWED_TENANTS.has(tenant)) {
    return NextResponse.json({ detail: "Unknown tenant policy." }, { status: 400 });
  }

  const hosted = process.env.NODE_ENV === "production";
  const token = process.env[`PLAYGROUND_TOKEN_${tenant.toUpperCase()}`];
  if (hosted && !token) return NextResponse.json({ detail: "Playground credential unavailable." }, { status: 503 });

  const rawBody = await request.text();
  if (new TextEncoder().encode(rawBody).byteLength > MAX_BODY_BYTES) {
    return NextResponse.json({ detail: "Request body is too large." }, { status: 413 });
  }

  let body: unknown;
  try {
    body = JSON.parse(rawBody);
  } catch {
    return NextResponse.json({ detail: "Request body must be valid JSON." }, { status: 400 });
  }
  if (!body || typeof body !== "object" || !Array.isArray((body as { messages?: unknown }).messages)) {
    return NextResponse.json({ detail: "Request must include a messages array." }, { status: 400 });
  }

  const input = body as {messages: unknown[]; max_tokens?: number; source?: {type?: string; content?: string}};
  if (input.max_tokens !== undefined && (!Number.isSafeInteger(input.max_tokens) ||
      input.max_tokens < 1 || input.max_tokens > 1024)) {
    return NextResponse.json({detail: "max_tokens must be an integer from 1 to 1024."}, {status: 400});
  }
  const messages = [];
  for (const message of input.messages) {
    if (!message || typeof message !== "object" || !("role" in message) || message.role !== "user" ||
        !("content" in message) || typeof message.content !== "string" || !message.content.trim()) {
      return NextResponse.json({detail: "Enter a user message with text content."}, {status: 400});
    }
    messages.push({role: "user", content: message.content});
  }
  if (!messages.length) return NextResponse.json({detail: "A user message is required."}, {status: 400});
  if (input.source !== undefined) {
    const source = input.source;
    if (!source || !["document", "tool"].includes(source.type ?? "") || typeof source.content !== "string" || !source.content.trim()) {
      return NextResponse.json({detail: "Invalid source content."}, {status: 400});
    }
    const callId = crypto.randomUUID();
    messages.push({role: "assistant", content: null, tool_calls: [{id: callId, type: "function",
      function: {name: source.type === "document" ? "retrieve_document" : "read_tool_output", arguments: "{}"}}]});
    messages.push({role: "tool", tool_call_id: callId, content: source.content});
  }

  const requestId = crypto.randomUUID();
  const deadline = AbortSignal.timeout(50_000);
  const signal = AbortSignal.any([request.signal, deadline]);
  const responseHeaders = {"Cache-Control": "no-store", "X-Request-ID": requestId};
  try {
    const path = process.env.CONTROLPLANE_DEMO_FIXTURE === "1" ? "/v1/demo/chat/completions" : "/v1/chat/completions";
    const upstream = await fetch(`${baseUrl}${path}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-ControlPlane-Tenant": token ? `demo-${tenant}` : tenant,
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        "X-Request-ID": requestId,
      },
      body: JSON.stringify({messages, stream: false, max_tokens: input.max_tokens}),
      redirect: "error",
      cache: "no-store",
      signal,
    });
    const responseText = await upstream.text();
    let parsed: unknown;
    try {
      parsed = JSON.parse(responseText);
    } catch {
      return NextResponse.json({request_id: requestId, code: "gateway_infrastructure", detail: upstream.status === 410
        ? "The configured gateway deployment has been removed."
        : "Gateway returned a non-JSON response." }, { status: upstream.status === 504 ? 504 : 502, headers: responseHeaders });
    }
    if (!upstream.ok) {
      return NextResponse.json({
        request_id: requestId, code: upstream.headers.get("X-ControlPlane-Error") || "gateway_error",
        detail: (parsed as {detail?: string} | null)?.detail || "Gateway request failed.",
      }, {status: upstream.status, headers: responseHeaders});
    }
    const response = NextResponse.json(parsed, {
      status: upstream.status,
      headers: responseHeaders,
    });
    const key = token || (!hosted && process.env.RECEIPT_SIGNING_KEY);
    const metadata = (parsed as {controlplane?: {request_id?: string}} | null)?.controlplane;
    if (key && upstream.ok && metadata?.request_id === requestId) {
      response.cookies.set(receiptCookie, issueReceipt(key, tenant, requestId), {
        path: receiptPath(requestId), maxAge: receiptLifetime, httpOnly: true, sameSite: "strict", secure: hosted,
      });
    }
    return response;
  } catch {
    return NextResponse.json({
      request_id: requestId,
      code: deadline.aborted ? "proxy_deadline" : "gateway_transport",
      detail: deadline.aborted ? "The playground deadline expired." : "Gateway connection interrupted.",
    }, {status: deadline.aborted ? 504 : 502, headers: responseHeaders});
  }
}
