// Gateway: forwards /api/v1/* to the Python API with the session token and gateway secret.
import {
  GatewayConfigError,
  SESSION_COOKIE,
  apiOrigin,
  errorJson,
  gatewayHeaders,
  readCookie,
  sameOrigin,
} from "@/lib/server/gateway";
import { INVITE_ONLY_SOLVING, SOLVING_LATER_VI, isSolvingApiPath, refusedByThisBuild } from "@/lib/features";
import { INVITED_HEADER, LIMITS_UNAVAILABLE_REFUSAL, admitSolve, spentFromUsage, withTrustLabel } from "@/lib/server/invite";
import { inviteStore } from "@/lib/server/invite-store";
import { isInvited } from "@/lib/server/invite-request";
import {
  ATTEMPT_TIMEOUT_MS,
  type WakeResult,
  fetchWithWake,
  logWake,
  stillWakingDetails,
} from "@/lib/server/upstream-retry";

const FORWARD_REQUEST_HEADERS = ["content-type", "accept", "cf-access-jwt-assertion"];
const FORWARD_RESPONSE_HEADERS = [
  "content-type",
  "cache-control",
  "content-disposition",
  "retry-after",
  "x-request-id",
  "x-content-type-options",
  "content-security-policy",
];
const MAX_BODY_BYTES = 21 * 1024 * 1024;
const TIMEOUT_MS = ATTEMPT_TIMEOUT_MS;

async function proxy(request: Request, context: { params: Promise<{ path: string[] }> }): Promise<Response> {
  if (!sameOrigin(request)) {
    return errorJson(403, "forbidden", "Yêu cầu không hợp lệ (khác nguồn gốc).");
  }
  const { path } = await context.params;
  if (path.some((segment) => segment === ".." || segment.includes("/"))) {
    return errorJson(400, "bad_request", "Đường dẫn không hợp lệ.");
  }
  // Invite build: solving is open only to a browser with a valid invite cookie (lib/server/invite.ts).
  const inviteSolving = INVITE_ONLY_SOLVING && isSolvingApiPath(path);
  const invited = inviteSolving && (await isInvited(request));
  if (refusedByThisBuild(path, undefined, invited)) {
    // Preview build: these screens are not shipped (or not for this visitor), so no call may reach the API.
    return errorJson(403, "feature_disabled", SOLVING_LATER_VI);
  }
  const length = Number(request.headers.get("content-length") ?? "0");
  if (length > MAX_BODY_BYTES) {
    return errorJson(413, "payload_too_large", "Tệp quá lớn.");
  }

  const url = new URL(request.url);
  let target: string;
  let headers: Headers;
  try {
    target = `${apiOrigin()}/api/v1/${path.map(encodeURIComponent).join("/")}${url.search}`;
    headers = gatewayHeaders(request);
  } catch (error) {
    if (error instanceof GatewayConfigError) {
      return errorJson(503, "gateway_not_configured", "Máy chủ chưa được cấu hình. Hãy thử lại sau.");
    }
    throw error;
  }
  for (const name of FORWARD_REQUEST_HEADERS) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  const token = readCookie(request, SESSION_COOKIE);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  // Only after the invite cookie verified: the API then lets this request past its closed release gate
  // (services/api/app/api/deps.py invited_solving). `headers` starts empty, so a visitor cannot send it.
  if (invited) headers.set(INVITED_HEADER, "1");
  // Development convenience only: the API refuses dev admin tokens when ENVIRONMENT=production,
  // and production deployments must not set ADMIN_DEV_TOKEN (Cloudflare Access is used instead).
  if (path[0] === "admin" && process.env.ADMIN_DEV_TOKEN) {
    headers.set("X-Admin-Token", process.env.ADMIN_DEV_TOKEN);
  }

  // An invited new solve is admitted against the daily count and spend before it can reach the API.
  let release: (() => Promise<void>) | null = null;
  if (inviteSolving && request.method === "POST" && path[2] === "solve") {
    const store = await inviteStore();
    if (!store) return refusal(LIMITS_UNAVAILABLE_REFUSAL);
    const usageResult = await fetchWithWake(`${apiOrigin()}/api/v1/usage`, { headers, cache: "no-store" },
      { attemptTimeoutMs: TIMEOUT_MS, onRetry: logWake });
    if (!usageResult.ok) return notAnswered(usageResult);
    const usage = usageResult.response;
    if (!usage.ok) return passThrough(usage);
    const admission = await admitSolve(store, spentFromUsage(await usage.json().catch(() => null)));
    if (!admission.ok) return refusal(admission.refusal);
    release = admission.release;
  }

  const hasBody = !["GET", "HEAD"].includes(request.method);
  // Read once so a cold-start retry can resend it. GETs wait out a waking host; a POST is resent only when the
  // host's edge answered 429/502/503 for an app that was not up (it never saw the request), so no job runs twice.
  const body = hasBody ? await request.arrayBuffer() : undefined;
  const result = await fetchWithWake(target, {
    method: request.method,
    headers,
    body,
    redirect: "manual",
    cache: "no-store",
  }, { attemptTimeoutMs: TIMEOUT_MS, onRetry: logWake });
  if (!result.ok) {
    // No 202 reached us. A timeout may still have started the job upstream: keep the solve counted (fail closed);
    // an edge 429/502/503 to the end means the app never received it, so the admitted solve is given back.
    if (release && !result.timedOut && result.lastStatus !== null) await release();
    return notAnswered(result);
  }
  const upstream = result.response;
  // 202 = a new solve job was queued; anything else (cached 200, refusal, error) started nothing, so give it back.
  if (release && upstream.status !== 202) await release();

  if (inviteSolving && upstream.ok && upstream.headers.get("content-type")?.includes("application/json")) {
    // No release evaluation covers what runs here, so every finished solution reads "Tham khảo" (best effort).
    const body = withTrustLabel(await upstream.json());
    return Response.json(body, { status: upstream.status, headers: forwardedHeaders(upstream) });
  }
  return passThrough(upstream);
}

/** The host never produced an app response: still waking after the whole wait (edge 429/502/503), or unreachable. */
function notAnswered(result: Extract<WakeResult, { ok: false }>): Response {
  const waking = stillWakingDetails(result);
  if (waking) {
    return errorJson(503, "service_unavailable",
      "Máy chủ đang khởi động hoặc tạm thời không phản hồi. Hãy thử lại sau ít phút.", waking);
  }
  return errorJson(502, "api_unreachable", "Không kết nối được máy chủ. Hãy thử lại sau.");
}

function forwardedHeaders(upstream: Response): Headers {
  const responseHeaders = new Headers();
  for (const name of FORWARD_RESPONSE_HEADERS) {
    const value = upstream.headers.get(name);
    if (value) responseHeaders.set(name, value);
  }
  return responseHeaders;
}

function passThrough(upstream: Response): Response {
  return new Response(upstream.body, { status: upstream.status, headers: forwardedHeaders(upstream) });
}

function refusal(r: { status: number; code: string; message: string }): Response {
  return errorJson(r.status, r.code, r.message);
}

export { proxy as GET, proxy as POST, proxy as PATCH, proxy as PUT, proxy as DELETE };
