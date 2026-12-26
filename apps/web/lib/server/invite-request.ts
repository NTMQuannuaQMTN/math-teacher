// Request-level helpers for invite-only solving (pure logic in ./invite.ts).
import "server-only";
import { INVITE_COOKIE, inviteSecret, verifyInvite } from "./invite";
import { readCookie } from "./gateway";

/** Whether this request carries a valid invite cookie (always false when the secret is not configured). */
export async function isInvited(request: Request): Promise<boolean> {
  return verifyInvite(readCookie(request, INVITE_COOKIE), inviteSecret(process.env.MT_INVITE_SECRET));
}
