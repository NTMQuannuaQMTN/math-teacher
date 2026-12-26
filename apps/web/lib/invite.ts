"use client";
// Whether this browser may use invite-only solving (app/api/invite). The cookie is HttpOnly, so the page asks the
// server. Builds that are not invite-only never ask: there, solving is offered to everyone or to no one.
import { useEffect, useState } from "react";
import { INVITE_ONLY_SOLVING } from "@/lib/features";

export type InviteStatus = { invited: boolean; solves_left?: number; solves_per_day?: number; limits_available?: boolean };

export function useInvite(): InviteStatus | null {
  const [status, setStatus] = useState<InviteStatus | null>(INVITE_ONLY_SOLVING ? null : { invited: false });
  useEffect(() => {
    if (!INVITE_ONLY_SOLVING) return;
    let live = true;
    fetch("/api/invite", { credentials: "same-origin", cache: "no-store" })
      .then((r) => (r.ok ? (r.json() as Promise<InviteStatus>) : { invited: false }))
      .catch(() => ({ invited: false }))
      .then((s) => live && setStatus(s));
    return () => {
      live = false;
    };
  }, []);
  return status;
}
