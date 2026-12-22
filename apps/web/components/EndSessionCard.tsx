"use client";

// Session-only uploads: what is kept, for how long, and a button that ends the session and deletes everything now.
import { useState } from "react";
import { Button, Card, ErrorNote } from "@/components/ui";
import { ApiError, endSession } from "@/lib/api";
import { END_SESSION_LABEL_VI, RETENTION_TITLE_VI, RETENTION_VI } from "@/lib/retention";

export function EndSessionCard() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function end() {
    const sure = window.confirm(
      "Kết thúc phiên sẽ xoá vĩnh viễn mọi tài liệu và câu hỏi trong phiên này. Không thể khôi phục. Tiếp tục?",
    );
    if (!sure) return;
    setBusy(true);
    setError(null);
    try {
      await endSession();
      // The cookie is gone: a full reload shows the landing page again.
      window.location.assign("/");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Chưa xoá được dữ liệu. Hãy thử lại.");
      setBusy(false);
    }
  }

  return (
    <Card>
      <h2 className="text-lg font-semibold">{RETENTION_TITLE_VI}</h2>
      <ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-muted">
        {RETENTION_VI.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
      <ErrorNote message={error} />
      <Button variant="danger" className="mt-4" onClick={() => void end()} disabled={busy}>
        {busy ? "Đang xoá…" : END_SESSION_LABEL_VI}
      </Button>
    </Card>
  );
}
