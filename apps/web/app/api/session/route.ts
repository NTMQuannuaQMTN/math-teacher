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
import { type WakeResult, fetchWithWake, logWake, stillWakingDetails } from "@/lib/server/upstream-retry";

const WAKING_VI = "Máy chủ đang khởi động hoặc tạm thời không phản hồi. Hãy thử lại sau ít phút.";

/** The cold host never answered within the wake budget (an edge 429/502/503) or could not be reached at all. */
function notAnswered(result: Extract<WakeResult, { ok: false }>, unreachable: string): Response {
  const waking = stillWakingDetails(result);
  return waking
    ? errorJson(503, "service_unavailable", WAKING_VI, waking)
    : errorJson(502, "api_unreachable", unreachable);
}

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
  const result = await fetchWithWake(target.url, { headers: target.headers, cache: "no-store" }, { onRetry: logWake });
  if (!result.ok) return notAnswered(result, "Không kết nối được máy chủ. Hãy thử lại sau.");
  const response = result.response;
  if (response.ok) return Response.json({ authenticated: true });
  // Only the API's own verdict (401) ends the session; an app 5xx must not log the visitor out.
  if (response.status >= 500) return errorJson(503, "service_unavailable", WAKING_VI);
  return Response.json({ authenticated: false }, { headers: { "Set-Cookie": clearedSessionCookie() } });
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
  // Retried only while the host's edge answers for an app that is not up yet: the API has then not seen the
  // single-use Turnstile token, so the same token is still valid. Turnstile tokens live 300 s: this wait is ≤ 90 s and
  // the browser starts no new request after 190 s (lib/wake.ts), so the last attempt starts ≤ 280 s after the token.
  const result = await fetchWithWake(target.url, {
    method: "POST",
    headers: target.headers,
    body: JSON.stringify({ turnstile_token: turnstileToken }),
    cache: "no-store",
  }, { onRetry: logWake });
  if (!result.ok) return notAnswered(result, "Không kết nối được máy chủ. Hãy thử lại sau.");
  const response = result.response;
  if (!response.ok) {
    const isJson = response.headers.get("content-type")?.includes("application/json");
    if (!isJson) {
      // A non-JSON error the retry did not cover (e.g. a 504 or a plain 500 from the host)
      return errorJson(response.status >= 500 ? 503 : response.status, "service_unavailable", WAKING_VI);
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
    const result = await fetchWithWake(target.url, { method: "POST", headers: target.headers, cache: "no-store" },
      { onRetry: logWake });
    if (!result.ok && result.lastStatus === null) {
      return errorJson(502, "api_unreachable", "Không kết nối được máy chủ nên chưa xoá được dữ liệu. Hãy thử lại.");
    }
    if (!result.ok || !result.response.ok) {
      return errorJson(503, "service_unavailable",
        "Máy chủ đang khởi động hoặc tạm thời không phản hồi nên chưa xoá được dữ liệu. Hãy thử lại sau ít phút.");
    }
  }
  return new Response(null, { status: 204, headers: { "Set-Cookie": clearedSessionCookie() } });
}
