"use client";
// Invite-only solving (owner testing): exchange the invite code for an HttpOnly cookie. Not linked from the public
// pages; in builds that are not invite-only the API route answers 404 and this page says so.
import Link from "next/link";
import { useState } from "react";
import { Button, Card, ErrorNote } from "@/components/ui";
import { INVITE_ONLY_SOLVING, INVITE_TESTING_VI } from "@/lib/features";
import { useInvite } from "@/lib/invite";

export default function InvitePage() {
  const status = useInvite();
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  if (!INVITE_ONLY_SOLVING) {
    return <Card><p>Bản này không có chế độ mời.</p></Card>;
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const response = await fetch("/api/invite", {
        method: "POST",
        credentials: "same-origin",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ code }),
      });
      if (response.ok) {
        setDone(true);
        setCode("");
      } else {
        const body = (await response.json().catch(() => null)) as { error?: { message?: string } } | null;
        setError(body?.error?.message ?? "Không kích hoạt được mã mời.");
      }
    } catch {
      setError("Không kết nối được máy chủ.");
    } finally {
      setBusy(false);
    }
  }

  async function leave() {
    await fetch("/api/invite", { method: "DELETE", credentials: "same-origin" });
    window.location.reload();
  }

  const invited = done || status?.invited;
  return (
    <div className="mx-auto max-w-lg space-y-4">
      <Card>
        <h1 className="text-xl font-semibold">Thử nghiệm giải bài (chỉ dành cho người được mời)</h1>
        <p className="mt-2 text-sm">{INVITE_TESTING_VI}</p>
        {invited ? (
          <div className="mt-4 space-y-3">
            <p role="status" className="rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-900">
              Trình duyệt này đã được mời.
              {status?.solves_left !== undefined && ` Còn ${status.solves_left}/${status.solves_per_day} lượt giải mới hôm nay.`}
            </p>
            <p className="text-sm">
              Tải đề lên và xác nhận câu hỏi như bình thường; nút “Giải bài” sẽ hiện ở từng câu.{" "}
              <Link href="/" className="text-brand underline">Về trang chính</Link>
            </p>
            <Button variant="secondary" onClick={() => void leave()}>Bỏ lời mời trên trình duyệt này</Button>
          </div>
        ) : (
          <form onSubmit={(e) => void submit(e)} className="mt-4 space-y-3">
            <label className="block text-sm font-medium" htmlFor="invite-code">Mã mời</label>
            <input id="invite-code" type="password" autoComplete="off" value={code} onChange={(e) => setCode(e.target.value)}
              className="w-full rounded-lg border border-line px-3 py-2" />
            <Button type="submit" disabled={busy || !code}>Kích hoạt</Button>
          </form>
        )}
        <ErrorNote message={error} />
      </Card>
    </div>
  );
}
