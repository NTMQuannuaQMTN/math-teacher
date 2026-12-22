// Guest session: Turnstile token in, httpOnly session cookie out. The token never reaches page scripts.
import {
  GatewayConfigError,
  SESSION_COOKIE,
  apiOrigin,
  clearedSessionCookie,
  errorJson,
  gatewayHeaders,
  readCookie,
  sameOrigin,
  sessionCookie,
} from "@/lib/server/gateway";

/** Validated upstream target and headers, or a 503 when the gateway is not configured (fail closed). */
function upstream(request: Request, path: string): { url: string; headers: Headers } | Response {
  try {
    return { url: `${apiOrigin()}${path}`, headers: gatewayHeaders(request) };
  } catch (error) {
    if (error instanceof GatewayConfigError) {
      return errorJson(503, "gateway_not_configured", "Máy chủ chưa được cấu hình. Hãy thử lại sau.");
    }
    throw error;
  }
}

export async function GET(request: Request): Promise<Response> {
  const token = readCookie(request, SESSION_COOKIE);
  if (!token) return Response.json({ authenticated: false });
  const target = upstream(request, "/api/v1/auth/me");
  if (target instanceof Response) return target;
  target.headers.set("Authorization", `Bearer ${token}`);
  try {
    const response = await fetch(target.url, { headers: target.headers, cache: "no-store" });
    if (response.ok) return Response.json({ authenticated: true });
    return Response.json({ authenticated: false }, { headers: { "Set-Cookie": clearedSessionCookie() } });
  } catch {
    return errorJson(502, "api_unreachable", "Không kết nối được máy chủ. Hãy thử lại sau.");
  }
}

export async function POST(request: Request): Promise<Response> {
  if (!sameOrigin(request)) return errorJson(403, "forbidden", "Yêu cầu không hợp lệ.");
  let turnstileToken: string | null = null;
  try {
    const body = (await request.json()) as { turnstileToken?: unknown };
    turnstileToken = typeof body.turnstileToken === "string" ? body.turnstileToken : null;
  } catch {
    // empty body is allowed when Turnstile is disabled (development)
  }
  const target = upstream(request, "/api/v1/auth/guest");
  if (target instanceof Response) return target;
  target.headers.set("Content-Type", "application/json");
  let response: Response;
  try {
    response = await fetch(target.url, {
      method: "POST",
      headers: target.headers,
      body: JSON.stringify({ turnstile_token: turnstileToken }),
      cache: "no-store",
    });
  } catch {
    return errorJson(502, "api_unreachable", "Không kết nối được máy chủ. Hãy thử lại sau.");
  }
  if (!response.ok) {
    const isJson = response.headers.get("content-type")?.includes("application/json");
    if (!isJson) {
      // e.g. an HTML 502/503 page from the host while the API is waking up
      return errorJson(response.status >= 500 ? 503 : response.status, "service_unavailable",
        "Máy chủ đang khởi động hoặc tạm thời không phản hồi. Hãy thử lại sau ít phút.");
    }
    const headers = new Headers({ "content-type": "application/json" });
    const retryAfter = response.headers.get("retry-after");
    if (retryAfter) headers.set("retry-after", retryAfter);
    return new Response(response.body, { status: response.status, headers });
  }
  const session = (await response.json()) as { token: string; expires_at: string };
  return Response.json(
    { authenticated: true },
    { status: 201, headers: { "Set-Cookie": sessionCookie(session.token, new Date(session.expires_at)) } },
  );
}

// End the session: the API revokes it and deletes the guest's uploads (session-only retention). The cookie is cleared
// only once the API confirmed; otherwise the visitor would lose access while the data stayed until the session's
// expiry, so the error is shown instead and "Kết thúc phiên" can be pressed again.
export async function DELETE(request: Request): Promise<Response> {
  if (!sameOrigin(request)) return errorJson(403, "forbidden", "Yêu cầu không hợp lệ.");
  const token = readCookie(request, SESSION_COOKIE);
  if (token) {
    const target = upstream(request, "/api/v1/auth/logout");
    if (target instanceof Response) return target;
    target.headers.set("Authorization", `Bearer ${token}`);
    let response: Response;
    try {
      response = await fetch(target.url, { method: "POST", headers: target.headers, cache: "no-store" });
    } catch {
      return errorJson(502, "api_unreachable", "Không kết nối được máy chủ nên chưa xoá được dữ liệu. Hãy thử lại.");
    }
    if (!response.ok) {
      return errorJson(503, "service_unavailable",
        "Máy chủ đang khởi động hoặc tạm thời không phản hồi nên chưa xoá được dữ liệu. Hãy thử lại sau ít phút.");
    }
  }
  return new Response(null, { status: 204, headers: { "Set-Cookie": clearedSessionCookie() } });
}
