// Typed browser client for the same-origin gateway. Types are generated from the API's OpenAPI schema.
import type { components } from "./api-types";
import { untilAwake } from "./wake";

export type Schemas = components["schemas"];
export type DocumentOut = Schemas["DocumentOut"];
export type DocumentSummary = Schemas["DocumentSummaryOut"];
export type QuestionOut = Schemas["QuestionOut"];
export type QuestionPatch = Schemas["QuestionPatchIn"];
export type JobOut = Schemas["JobOut"];
export type UsageOut = Schemas["UsageOut"];
export type AdminUsageOut = Schemas["AdminUsageOut"];
export type FlagOut = Schemas["FlagOut"];
export type LatexCheckOut = Schemas["LatexCheckOut"];
export type UploadOut = Schemas["UploadOut"];
export type ConfirmAllOut = Schemas["ConfirmAllOut"];
export type SolutionOut = Schemas["SolutionOut"];
export type SolveRequestOut = Schemas["SolveRequestOut"];
export type FigureOut = Schemas["FigureOut"];
export type VerificationStatus = NonNullable<SolutionOut["verification_status"]>;
export type CurriculumStatus = NonNullable<SolutionOut["curriculum_status"]>;
export type Topic = QuestionOut["topics"][number];

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details: unknown = null,
  ) {
    super(message);
  }
}

async function parse<T>(response: Response): Promise<T> {
  if (response.status === 204) return undefined as T;
  const isJson = response.headers.get("content-type")?.includes("application/json");
  const body: unknown = isJson ? await response.json() : null;
  if (!response.ok) {
    const error = (body as { error?: { code?: string; message?: string; details?: unknown } } | null)?.error;
    throw new ApiError(
      response.status,
      error?.code ?? "http_error",
      error?.message ?? "Đã xảy ra lỗi. Hãy thử lại.",
      error?.details ?? null,
    );
  }
  return body as T;
}

/** A cold API: requests the gateway says never reached it are sent again for a while (lib/wake.ts). */
export function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  return untilAwake(async () => {
    let response: Response;
    try {
      response = await fetch(`/api/v1${path}`, { ...init, credentials: "same-origin", cache: "no-store" });
    } catch {
      throw new ApiError(0, "network_error", "Mất kết nối mạng. Hãy kiểm tra Internet và thử lại.");
    }
    return parse<T>(response);
  });
}

export function jsonBody(method: string, body: unknown): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

/** Resends the same Turnstile token only while the gateway says the API never received it (still waking). */
export function ensureSession(turnstileToken: string | null): Promise<void> {
  return untilAwake(async () => {
    const response = await fetch("/api/session", jsonBody("POST", { turnstileToken }));
    await parse<unknown>(response);
  });
}

export function hasSession(): Promise<boolean> {
  return untilAwake(async () => {
    const response = await fetch("/api/session", { cache: "no-store" });
    const body = await parse<{ authenticated: boolean }>(response);
    return body.authenticated;
  });
}

/** End the guest session; the API deletes its uploads and everything made from them. */
export async function endSession(): Promise<void> {
  let response: Response;
  try {
    response = await fetch("/api/session", { method: "DELETE", cache: "no-store" });
  } catch {
    throw new ApiError(0, "network_error", "Mất kết nối mạng nên chưa xoá được dữ liệu. Hãy thử lại.");
  }
  await parse<void>(response);
}

/** Upload with progress (fetch has no upload progress events). */
export function uploadDocument(file: File, onProgress: (fraction: number) => void): Promise<UploadOut> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/v1/documents");
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(event.loaded / event.total);
    };
    xhr.onerror = () => reject(new ApiError(0, "network_error", "Mất kết nối mạng khi tải lên."));
    xhr.onload = () => {
      let body: unknown = null;
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        // non-JSON error body
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(body as UploadOut);
      } else {
        const error = (body as { error?: { code?: string; message?: string } } | null)?.error;
        reject(new ApiError(xhr.status, error?.code ?? "http_error", error?.message ?? "Tải lên thất bại."));
      }
    };
    const form = new FormData();
    form.append("file", file);
    xhr.send(form);
  });
}

export const TOPIC_LABELS: Record<Topic, string> = {
  algebra: "Đại số",
  geometry: "Hình học",
  number_theory: "Số học",
  combinatorics: "Tổ hợp",
};

export const STATUS_LABELS: Record<QuestionOut["review_status"], string> = {
  pending: "Chờ kiểm tra",
  flagged: "Cần sửa",
  confirmed: "Đã xác nhận",
};

export const DOCUMENT_STATUS_LABELS: Record<DocumentSummary["status"], string> = {
  uploaded: "Đã tải lên",
  processing: "Đang nhận dạng",
  needs_review: "Chờ kiểm tra",
  failed: "Lỗi",
};

export function formatSgd(value: string | number): string {
  return `${Number(value).toFixed(4)} SGD`;
}

export const VERIFICATION_LABELS: Record<VerificationStatus, { label: string; help: string }> = {
  VERIFIED: { label: "Đã kiểm chứng", help: "Đáp số đã được công cụ toán học kiểm tra chính xác." },
  PARTIALLY_VERIFIED: {
    label: "Kiểm chứng một phần",
    help: "Đáp số hoặc mệnh đề đã được kiểm tra, nhưng chưa phải mọi bước lập luận.",
  },
  UNVERIFIED: { label: "Chưa kiểm chứng", help: "Chưa có công cụ nào xác nhận lời giải này. Hãy đọc kỹ từng bước." },
  INCORRECT: { label: "Có thể sai", help: "Công cụ kiểm tra phát hiện đáp số không đúng." },
  UNSOLVED: { label: "Chưa giải được", help: "Hệ thống chưa tìm được lời giải đáng tin cậy." },
};

export type TrustLevel = SolutionOut["trust"];
/**
 * "trust_not_assessed" is web-only: in invite-only solving the gateway puts it (lib/server/invite.ts withTrustLabel) in
 * place of "verified" or a missing label, so every invited solution reads as best effort.
 */
export type TrustReason = SolutionOut["trust_reasons"][number] | "trust_not_assessed";

/**
 * The one label students read first (services/api/app/verification/trust.py). "verified" never means "proved": the
 * answer was checked exactly and a second, independent read found no error.
 */
export const TRUST_LABELS: Record<Exclude<TrustLevel, "none">, { label: string; help: string }> = {
  verified: {
    label: "Đã kiểm chứng",
    help:
      "Đáp số đã được công cụ toán học kiểm tra chính xác và một lượt kiểm tra độc lập đã đọc lại từng bước, không thấy " +
      "lỗi. Đây chưa phải là chứng minh tuyệt đối: chỗ nào chưa hiểu, em hãy hỏi lại thầy cô.",
  },
  best_effort: {
    label: "Tham khảo — chưa kiểm chứng đầy đủ",
    help: "Lời giải này có thể còn sai sót. Hãy đọc với tinh thần phản biện và tự kiểm tra từng bước, vì:",
  },
};

export const TRUST_REASONS_VI: Record<TrustReason, string> = {
  answer_partially_checked: "đáp số hoặc mệnh đề chỉ được kiểm tra trên một số trường hợp, chưa được kiểm tra chính xác;",
  answer_not_checked: "chưa có công cụ toán học nào kiểm tra được đáp số hay chứng minh này;",
  steps_not_reviewed: "các bước lập luận chưa được lượt kiểm tra thứ hai đọc lại;",
  ocr_uncertain:
    "đề bài được nhận dạng từ ảnh, AI chưa chắc chắn ở vài chỗ và em đã xác nhận mà không sửa — hãy đối chiếu lại với đề gốc;",
  question_changed: "đề bài đã được sửa sau khi giải, nên lời giải này là của đề cũ;",
  trust_not_assessed:
    "đây là chế độ thử nghiệm: phần giải bài chưa qua đợt đánh giá trước khi mở công khai, nên mọi lời giải chỉ để tham khảo và chưa được giáo viên duyệt;",
};

export const CURRICULUM_LABELS: Record<CurriculumStatus, string> = {
  COMPLIANT: "Đúng chương trình lớp 9",
  COMPLIANT_WITH_WARNINGS: "Đúng chương trình, có lưu ý trình bày",
  NON_COMPLIANT: "Dùng kiến thức ngoài chương trình",
  NOT_CHECKED: "Chưa kiểm tra chương trình",
};
