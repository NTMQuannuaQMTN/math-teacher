// Solving, hints, "Tự làm bài" (step checking), full solutions and the geometry figure ("Vẽ hình") are not part of the
// free preview yet: the preview
// build (`npm run build:preview`) sets NEXT_PUBLIC_MT_SOLVING=off, which is inlined at build time, so those screens and
// their API calls are left out of the bundle. Every other build (dev, E2E, the full product) keeps them.
// scripts/check-preview-output.mjs fails a preview build that still ships the solving UI.
export const SOLVING_ENABLED = process.env.NEXT_PUBLIC_MT_SOLVING !== "off";

/** Shown wherever the full product would offer solving; keep in step with components/Landing.tsx. */
export const SOLVING_LATER_VI =
  "Lời giải, gợi ý và hướng dẫn giải từng bước chưa có trong bản xem trước — phần này đang được phát triển. " +
  "Hiện bạn có thể xem và kiểm tra lại đề đã nhận dạng.";

/**
 * API paths (after /api/v1/) of solving, hints, figures and tutoring. The preview gateway refuses them
 * (app/api/v1/[...path]/route.ts) on top of the API's own refusal (services/api: Settings.solving_available), so a
 * visitor cannot start model spending by calling the API around the hidden screens. Keep in step with the API routes
 * marked `dependencies=SOLVING` (services/api/app/api/v1/routes.py).
 */
export function isSolvingApiPath(path: readonly string[]): boolean {
  const [head, , action] = path;
  if (head === "sessions" || head === "geometry") return true;
  return head === "questions" && ["solve", "solution", "hints", "figure"].includes(action ?? "");
}
