"use client";

// Ensures a guest session exists before rendering app pages. Visitors without a session see the landing explanation
// (rendered on the server too, so it never depends on passing the challenge); the Turnstile widget sits in its
// "Bắt đầu" panel and only session creation waits for it. Without a site key (development) the session is created
// directly. The API still verifies every token server-side and rate-limits guest sessions; this file only changes
// what the visitor sees.
import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { Landing } from "@/components/Landing";
import { ApiError, ensureSession, hasSession } from "@/lib/api";
import { prewarm, startGate } from "@/lib/wake";
import {
  type VerifyProblem,
  WAKING_AFTER_MS,
  WAKING_VI,
  describeSessionError,
  describeTurnstileError,
  scriptLoadProblem,
} from "@/lib/turnstile";

type TurnstileApi = {
  render: (el: HTMLElement, options: Record<string, unknown>) => string;
  reset: (id: string) => void;
  remove: (id: string) => void;
};

declare global {
  interface Window {
    turnstile?: TurnstileApi;
  }
}

const TURNSTILE_SRC = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
const SCRIPT_TIMEOUT_MS = 20_000;

let scriptPromise: Promise<void> | null = null;

/** Loads the Turnstile script once; rejects when it is blocked or does not arrive in time (so the UI can say so). */
function loadTurnstile(): Promise<void> {
  if (window.turnstile) return Promise.resolve();
  scriptPromise ??= new Promise<void>((resolve, reject) => {
    const script = document.createElement("script");
    script.src = TURNSTILE_SRC;
    script.async = true;
    const fail = () => {
      scriptPromise = null;
      script.remove();
      reject(new Error("turnstile script unavailable"));
    };
    const timer = window.setTimeout(fail, SCRIPT_TIMEOUT_MS);
    script.onload = () => {
      window.clearTimeout(timer);
      if (window.turnstile) resolve();
      else fail();
    };
    script.onerror = () => {
      window.clearTimeout(timer);
      fail();
    };
    document.head.appendChild(script);
  });
  return scriptPromise;
}

/** How "Thử lại" recovers: a fresh widget token, a new session check, a direct session (dev), or a page reload. */
type Retry = "widget" | "check" | "create" | "reload";
type Problem = VerifyProblem & { retry: Retry };
type Phase = "checking" | "challenge" | "creating" | "ready" | "error";

export function SessionGate({
  children,
  turnstileSiteKey,
  hasSessionCookie,
}: {
  children: ReactNode;
  turnstileSiteKey: string;
  hasSessionCookie: boolean;
}) {
  const [phase, setPhase] = useState<Phase>(hasSessionCookie ? "checking" : turnstileSiteKey ? "challenge" : "creating");
  const [problem, setProblem] = useState<Problem | null>(null);
  const [scriptReady, setScriptReady] = useState(false);
  // A cold API is waited out (≤ ~90 s per request, resent for up to ~4.7 min in all: lib/wake.ts); after a few
  // seconds say so instead of a bare "Đang tạo phiên…".
  const [waking, setWaking] = useState(false);
  const widgetEl = useRef<HTMLDivElement>(null);
  const widgetId = useRef<string | null>(null);

  const fail = useCallback((p: Problem) => {
    setProblem(p);
    setPhase("error");
  }, []);

  const create = useCallback(
    async (token: string | null) => {
      setProblem(null);
      setPhase("creating");
      try {
        await ensureSession(token);
        setPhase("ready");
      } catch (err) {
        const p =
          err instanceof ApiError
            ? describeSessionError(err.code, err.message)
            : describeSessionError("network_error", "Mất kết nối mạng. Hãy kiểm tra Internet và thử lại.");
        // A Turnstile token is single-use: any retry needs a fresh one from the widget.
        fail({ ...p, retry: token ? "widget" : "create" });
      }
    },
    [fail],
  );

  const check = useCallback(() => {
    setProblem(null);
    setPhase("checking");
    hasSession()
      .then((ok) => {
        if (ok) setPhase("ready");
        else if (turnstileSiteKey) setPhase("challenge");
        else void create(null);
      })
      .catch((err: unknown) => {
        const p =
          err instanceof ApiError
            ? describeSessionError(err.code, err.message)
            : describeSessionError("network_error", "Không kết nối được máy chủ.");
        fail({ ...p, retry: "check" });
      });
  }, [create, fail, turnstileSiteKey]);

  // First load: confirm an existing session, or start the right path for a new visitor. A new visitor reads the
  // landing and passes the challenge first, so wake a sleeping API now (the session check already does that).
  useEffect(() => {
    startGate({ hasSessionCookie, turnstileSiteKey }, { prewarm, check, createWithoutToken: () => void create(null) });
  }, []); // once on mount: the server already told us whether a session cookie exists

  useEffect(() => {
    setWaking(false);
    if (phase !== "creating" && phase !== "checking") return;
    const timer = window.setTimeout(() => setWaking(true), WAKING_AFTER_MS);
    return () => window.clearTimeout(timer);
  }, [phase]);

  const wantWidget = Boolean(turnstileSiteKey) && phase !== "ready" && phase !== "checking";

  useEffect(() => {
    if (!wantWidget || scriptReady) return;
    let cancelled = false;
    loadTurnstile().then(
      () => !cancelled && setScriptReady(true),
      () => !cancelled && fail({ ...scriptLoadProblem(), retry: "reload" }),
    );
    return () => {
      cancelled = true;
    };
  }, [wantWidget, scriptReady, fail]);

  // Latest handlers for the widget callbacks, so the widget is rendered once and never re-created by re-renders.
  const handlers = useRef({ create, fail });
  handlers.current = { create, fail };

  useEffect(() => {
    if (!wantWidget || !scriptReady || !widgetEl.current || !window.turnstile || widgetId.current) return;
    try {
      widgetId.current = window.turnstile.render(widgetEl.current, {
        sitekey: turnstileSiteKey,
        language: "vi",
        // No silent retry loop: a failure is shown with its code and "Xác minh lại" resets the widget explicitly.
        retry: "never",
        "refresh-expired": "auto",
        callback: (token: string) => void handlers.current.create(token),
        "error-callback": (code: string) => {
          handlers.current.fail({ ...describeTurnstileError(code), retry: "widget" });
          return true; // handled: Turnstile should not throw or retry on its own
        },
        "unsupported-callback": () => handlers.current.fail({ ...describeTurnstileError("110500"), retry: "widget" }),
      });
    } catch {
      fail({ ...describeTurnstileError("render_failed"), siteSide: true, retry: "reload" });
    }
  }, [wantWidget, scriptReady, turnstileSiteKey, fail]);

  // Remove the widget once it is no longer needed (session ready) or the gate unmounts.
  useEffect(() => {
    if (wantWidget) return;
    if (widgetId.current) window.turnstile?.remove(widgetId.current);
    widgetId.current = null;
  }, [wantWidget]);
  useEffect(
    () => () => {
      if (widgetId.current) window.turnstile?.remove(widgetId.current);
      widgetId.current = null;
    },
    [],
  );

  const retry = () => {
    if (!problem) return;
    switch (problem.retry) {
      case "widget":
        setProblem(null);
        setPhase("challenge");
        if (widgetId.current && window.turnstile) window.turnstile.reset(widgetId.current);
        break;
      case "check":
        check();
        break;
      case "create":
        void create(null);
        break;
      case "reload":
        window.location.reload();
        break;
    }
  };

  if (phase === "ready") return <>{children}</>;
  if (phase === "checking" && hasSessionCookie && !problem) {
    // Returning visitor: avoid flashing the landing while the existing session is confirmed.
    return (
      <p role="status" className="mt-16 text-center text-muted">
        {waking ? WAKING_VI : "Đang chuẩn bị…"}
      </p>
    );
  }

  const start = (
    <div>
      {turnstileSiteKey ? (
        <p className="text-sm font-medium">Xác minh một lần để bắt đầu tải đề:</p>
      ) : null}
      <div ref={widgetEl} className={turnstileSiteKey ? "mt-3 flex min-h-[65px] justify-center" : "hidden"} />
      {phase === "challenge" && turnstileSiteKey && !scriptReady && (
        <p role="status" className="mt-2 text-sm text-muted">
          Đang tải công cụ xác minh…
        </p>
      )}
      {(phase === "creating" || phase === "checking") && (
        <p role="status" className="mt-3 text-sm text-muted">
          {waking ? WAKING_VI : phase === "creating" ? "Đang tạo phiên làm việc…" : "Đang kiểm tra phiên làm việc…"}
        </p>
      )}
      {problem && (
        <div role="alert" className="mt-4 rounded-xl border border-red-200 bg-red-50 p-4 text-left">
          <p className="font-medium text-red-800">{problem.title}</p>
          <p className="mt-1 text-sm text-red-900/80">{problem.hint}</p>
          <p className="mt-2 font-mono text-xs text-red-900/70">
            Mã lỗi: {problem.code}
            {problem.siteSide ? " · lỗi phía hệ thống" : ""}
          </p>
          <button
            type="button"
            className="mt-3 rounded-lg bg-brand px-4 py-2 text-sm font-semibold text-white"
            onClick={retry}
          >
            {problem.retry === "widget" ? "Xác minh lại" : problem.retry === "reload" ? "Tải lại trang" : "Thử lại"}
          </button>
        </div>
      )}
    </div>
  );

  return <Landing start={start} />;
}
