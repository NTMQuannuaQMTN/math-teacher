// Turns Cloudflare Turnstile client-side error codes and session-creation failures into actionable Vietnamese
// messages. Code families: https://developers.cloudflare.com/turnstile/troubleshooting/client-side-errors/error-codes/
// `siteSide` marks faults the visitor cannot fix (site key, domain, widget configuration, server secret).

export type VerifyProblem = {
  title: string;
  hint: string;
  /** Shown to the visitor so a report can be matched to the cause. */
  code: string;
  siteSide: boolean;
};

const SITE_SIDE_HINT =
  "Đây là lỗi cấu hình phía hệ thống, không phải do bạn. Bạn vẫn đọc được phần giới thiệu; hãy thử lại sau hoặc báo cho người quản lý trang kèm mã lỗi.";
const BOT_HINT =
  "Cloudflare chưa tin trình duyệt này. Hãy bấm “Xác minh lại”. Nếu vẫn lỗi: tắt VPN/proxy hoặc tiện ích chặn quảng cáo cho trang này, dùng Chrome, Safari, Edge hoặc Firefox bản thường (không phải trình duyệt tự động), hoặc thử mạng khác.";

export function describeTurnstileError(rawCode: unknown): VerifyProblem {
  const code = String(rawCode ?? "").trim() || "unknown";
  const c = Number.parseInt(code, 10);
  const is = (prefix: string) => code.startsWith(prefix);

  if (code === "110100" || code === "110110" || code === "400020" || code === "400070") {
    return { code, siteSide: true, title: "Khoá xác minh (site key) của trang không hợp lệ.", hint: SITE_SIDE_HINT };
  }
  if (code === "110200") {
    return { code, siteSide: true, title: "Tên miền này chưa được phép dùng bước xác minh.", hint: SITE_SIDE_HINT };
  }
  if (is("110420") || is("110430") || is("102") || is("103") || is("104") || is("105") || is("106")) {
    return { code, siteSide: true, title: "Bước xác minh được cấu hình sai.", hint: SITE_SIDE_HINT };
  }
  if (code === "110500" || code === "110510") {
    return {
      code,
      siteSide: false,
      title: "Trình duyệt này không được Cloudflare hỗ trợ hoặc đang giả lập trình duyệt khác.",
      hint: "Hãy cập nhật trình duyệt, tắt tiện ích đổi User-Agent, hoặc dùng Chrome, Safari, Edge hay Firefox mới.",
    };
  }
  if (code === "200100" || (c >= 110600 && c < 110700)) {
    return {
      code,
      siteSide: false,
      title: "Hết thời gian xác minh.",
      hint: "Hãy kiểm tra đồng hồ của máy (ngày giờ phải đúng, nên bật tự động) rồi bấm “Xác minh lại”.",
    };
  }
  if (is("100") || is("200") || is("120")) {
    return {
      code,
      siteSide: false,
      title: "Công cụ xác minh không khởi động được.",
      hint: "Hãy tải lại trang. Nếu vẫn lỗi, tắt tiện ích chặn quảng cáo hoặc chặn script cho trang này.",
    };
  }
  if (is("300") || is("600")) {
    return { code, siteSide: false, title: "Cloudflare chưa xác minh được bạn.", hint: BOT_HINT };
  }
  return { code, siteSide: false, title: "Không xác minh được.", hint: BOT_HINT };
}

/** The Turnstile script itself could not be loaded (network filter, ad blocker, offline). */
export function scriptLoadProblem(): VerifyProblem {
  return {
    code: "script_blocked",
    siteSide: false,
    title: "Không tải được công cụ xác minh của Cloudflare.",
    hint: "Trình duyệt hoặc mạng đang chặn challenges.cloudflare.com. Hãy tắt tiện ích chặn quảng cáo/script cho trang này, kiểm tra Internet hoặc thử mạng khác, rồi tải lại trang.",
  };
}

/** Shown while session creation or the session check is still waiting, after WAKING_AFTER_MS. */
export const WAKING_AFTER_MS = 4_000;
export const WAKING_VI =
  "Đang khởi động máy chủ, vui lòng chờ… Lần đầu sau một lúc không dùng có thể mất khoảng một phút; trang sẽ tự tiếp tục.";

/** Session creation (POST /api/session) failed after the widget produced a token. */
export function describeSessionError(code: string, message: string): VerifyProblem {
  switch (code) {
    case "turnstile_failed":
    case "turnstile_expired":
      return { code, siteSide: false, title: message, hint: "Mỗi mã xác minh chỉ dùng được một lần, nên cần xác minh lại." };
    case "turnstile_misconfigured":
      return { code, siteSide: true, title: "Máy chủ không kiểm tra được mã xác minh.", hint: SITE_SIDE_HINT };
    case "turnstile_unavailable":
    case "api_unreachable":
    case "service_unavailable":
    case "network_error":
      return {
        code,
        siteSide: false,
        title: message,
        hint: "Máy chủ của bản xem trước vẫn chưa khởi động xong dù đã chờ hơn một phút. Hãy chờ thêm một lúc rồi bấm “Xác minh lại”.",
      };
    case "rate_limited":
      return { code, siteSide: false, title: message, hint: "Mạng của bạn đã tạo quá nhiều phiên trong một giờ. Hãy thử lại sau." };
    case "gateway_not_configured":
      return { code, siteSide: true, title: "Máy chủ chưa được cấu hình đầy đủ.", hint: SITE_SIDE_HINT };
    default:
      return { code, siteSide: false, title: message, hint: "Hãy bấm “Xác minh lại”. Nếu vẫn lỗi, hãy thử lại sau." };
  }
}
