// Invite-only solving (owner testing, build mode NEXT_PUBLIC_MT_SOLVING=invite): GET says whether this browser is
// invited and how many new solves are left today; POST { code } exchanges the invite code for an HttpOnly cookie;
// DELETE drops the cookie. In any other build the route answers 404, so the public preview has no invite at all.
import { INVITE_ONLY_SOLVING } from "@/lib/features";
import { errorJson, sameOrigin } from "@/lib/server/gateway";
import {
  MAX_SOLVES_PER_DAY,
  clearedInviteCookie,
  codeMatches,
  inviteCookie,
  inviteSecret,
  issueInvite,
  solvesToday,
} from "@/lib/server/invite";
import { inviteStore } from "@/lib/server/invite-store";
import { isInvited } from "@/lib/server/invite-request";

const NO_STORE = { "cache-control": "no-store" };

function notHere(): Response {
  return errorJson(404, "not_found", "Không tìm thấy.");
}

export async function GET(request: Request): Promise<Response> {
  if (!INVITE_ONLY_SOLVING) return notHere();
  if (!(await isInvited(request))) return Response.json({ invited: false }, { headers: NO_STORE });
  const store = await inviteStore();
  const used = store ? await solvesToday(store) : MAX_SOLVES_PER_DAY;
  return Response.json(
    { invited: true, solves_left: Math.max(0, MAX_SOLVES_PER_DAY - used), solves_per_day: MAX_SOLVES_PER_DAY,
      limits_available: store !== null },
    { headers: NO_STORE },
  );
}

export async function POST(request: Request): Promise<Response> {
  if (!INVITE_ONLY_SOLVING) return notHere();
  if (!sameOrigin(request)) return errorJson(403, "forbidden", "Yêu cầu không hợp lệ.");
  const secret = inviteSecret(process.env.MT_INVITE_SECRET);
  if (!secret) return errorJson(503, "invite_not_configured", "Chế độ thử nghiệm chưa được bật.");
  let code: unknown = null;
  try {
    code = ((await request.json()) as { code?: unknown }).code;
  } catch {
    // fall through: no code
  }
  if (!(await codeMatches(code, secret))) {
    return errorJson(403, "invite_invalid", "Mã mời không đúng.");
  }
  const { value, expiry } = await issueInvite(secret);
  const secure = process.env.NODE_ENV === "production";
  return Response.json({ invited: true }, { status: 201, headers: { ...NO_STORE, "Set-Cookie": inviteCookie(value, expiry, secure) } });
}

export async function DELETE(request: Request): Promise<Response> {
  if (!INVITE_ONLY_SOLVING) return notHere();
  if (!sameOrigin(request)) return errorJson(403, "forbidden", "Yêu cầu không hợp lệ.");
  return new Response(null, { status: 204, headers: { "Set-Cookie": clearedInviteCookie() } });
}
