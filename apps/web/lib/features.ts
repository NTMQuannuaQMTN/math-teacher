// What this build offers, fixed at build time by NEXT_PUBLIC_MT_SOLVING (inlined, so screens a build leaves out are
// not in its bundle at all):
// - "off" — the free preview as launched: upload, OCR and review only. `npm run build:preview` sets it by default.
// - "preview" — the free preview with solving (`MT_PREVIEW_SOLVING=preview npm run build:preview`): solve, hints and
//   the full solution for algebra, number theory and combinatorics. Figures ("Vẽ hình") and the tutor ("Tự làm bài")
//   stay out: later phases. The API serves solving only when PREVIEW_SOLVING_ENABLED=true AND its release gate is
//   open (services/api/app/solvers/release_gate.py); this flag only decides what the web app ships.
// - "invite" — the free preview where solving is for invited testers only (`MT_PREVIEW_SOLVING=invite`): the "preview"
//   screens are shipped but shown only to a browser holding a valid invite cookie (app/api/invite), and the gateway
//   refuses solving calls from everyone else (403 feature_disabled), so the public preview stays upload/OCR/review only.
//   Invited solving is capped by the gateway on top of the API's own budget (lib/server/invite.ts).
// - anything else (dev, E2E, the full product) — everything.
// scripts/check-preview-output.mjs refuses a preview build that ships more than its mode allows.
const MODE = process.env.NEXT_PUBLIC_MT_SOLVING;
/** The solving screens are in this build (for everyone, or for invited testers only: see INVITE_ONLY_SOLVING). */
export const SOLVING_ENABLED = MODE !== "off";
export const TUTORING_ENABLED = MODE !== "off" && MODE !== "preview" && MODE !== "invite";
/** The free preview with solving: geometry questions are not solved (the API answers `topic_not_available`). */
export const PREVIEW_SOLVING = SOLVING_ENABLED && !TUTORING_ENABLED;
/** Solving is shipped but offered only to a browser with a valid invite (owner testing); the public cannot solve. */
export const INVITE_ONLY_SOLVING = MODE === "invite";
/** Solving offered to every visitor: what public copy (components/Landing.tsx) may promise. */
export const PUBLIC_SOLVING = SOLVING_ENABLED && !INVITE_ONLY_SOLVING;

/** Shown wherever the full product would offer solving; keep in step with components/Landing.tsx. */
export const SOLVING_LATER_VI =
  "Lời giải, gợi ý và hướng dẫn giải từng bước chưa có trong bản xem trước — phần này đang được phát triển. " +
  "Hiện bạn có thể xem và kiểm tra lại đề đã nhận dạng.";

/** Same wording as the API's PREVIEW_GEOMETRY_VI (services/api/app/solvers/service.py). */
export const PREVIEW_GEOMETRY_VI =
  "Bản xem trước chưa giải bài hình học — phần này sẽ có ở giai đoạn sau. Em vẫn có thể giải các bài đại số, số học " +
  "và tổ hợp.";

/**
 * API paths (after /api/v1/) of solving: solve, the solution and its hints. Keep in step with the API routes marked
 * `dependencies=SOLVING` (services/api/app/api/v1/routes.py).
 */
export function isSolvingApiPath(path: readonly string[]): boolean {
  const [head, , action] = path;
  return head === "questions" && ["solve", "solution", "hints"].includes(action ?? "");
}

/**
 * API paths of figures and tutoring sessions. Keep in step with the API routes marked `dependencies=TUTORING`.
 */
export function isTutoringApiPath(path: readonly string[]): boolean {
  const [head, , action] = path;
  if (head === "sessions" || head === "geometry") return true;
  return head === "questions" && action === "figure";
}

/**
 * Whether this build's gateway refuses a path (app/api/v1/[...path]/route.ts), on top of the API's own refusal, so a
 * visitor cannot start model spending by calling the API around the screens a build leaves out.
 */
export function refusedByThisBuild(
  path: readonly string[],
  build: { solving: boolean; tutoring: boolean; inviteOnly?: boolean } = {
    solving: SOLVING_ENABLED,
    tutoring: TUTORING_ENABLED,
    inviteOnly: INVITE_ONLY_SOLVING,
  },
  invited = false,
): boolean {
  const solvingOpen = build.solving && (!build.inviteOnly || invited);
  return (!solvingOpen && isSolvingApiPath(path)) || (!build.tutoring && isTutoringApiPath(path));
}

/** Shown to an invited tester (owner testing): honest about what this mode is and what it is not. */
export const INVITE_TESTING_VI =
  "Chế độ thử nghiệm giải bài chỉ dành cho người được mời (chủ dự án kiểm tra). Mọi lời giải đều để tham khảo, chưa " +
  "được giáo viên duyệt và có thể sai. Giới hạn: 3 lượt giải mới mỗi ngày, tối đa khoảng SGD 1 mỗi ngày, mỗi câu tối đa " +
  "khoảng SGD 0,30.";
