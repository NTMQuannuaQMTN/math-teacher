// What happens to a visitor's uploads (session-only retention). Shown on the landing page and next to the
// "Kết thúc phiên" button. Keep every sentence true of services/api/app/documents/retention.py and of
// SESSION_TTL_DAYS (the free-preview profile refuses more than 30 days; services/api/app/config.py).
export const SESSION_MAX_DAYS = 30;

export const RETENTION_TITLE_VI = "Dữ liệu của bạn được giữ bao lâu?";

export const END_SESSION_LABEL_VI = "Kết thúc phiên và xoá dữ liệu";

export const RETENTION_VI: readonly string[] = [
  `Tệp bạn tải lên, ảnh từng trang và các câu đã nhận dạng chỉ gắn với phiên khách trên trình duyệt này. Một phiên kéo dài tối đa ${SESSION_MAX_DAYS} ngày kể từ lúc bắt đầu.`,
  `Bấm “${END_SESSION_LABEL_VI}” để xoá ngay tất cả: tệp gốc, ảnh từng trang, các câu đã nhận dạng và bản nhận dạng lưu tạm. Tài liệu đang nhận dạng dở sẽ bị xoá ngay khi nhận dạng xong.`,
  "Khi phiên hết hạn, không ai mở lại được các dữ liệu đó và hệ thống tự xoá hẳn ở lượt dọn dẹp kế tiếp.",
  `Nếu bạn xoá cookie hoặc đổi trình duyệt khi phiên còn hạn, bạn sẽ không mở lại được tài liệu, nhưng chúng chỉ bị xoá khi phiên hết hạn (tối đa ${SESSION_MAX_DAYS} ngày). Muốn xoá ngay, hãy bấm “Kết thúc phiên” trước.`,
  "Chỉ còn lại sổ chi phí AI không gắn với bạn (mô hình, số token, chi phí, thời điểm; không có nội dung đề) để giữ ngân sách, và bộ đếm giới hạn lượt dùng, tự xoá sau một ngày.",
  "Để nhận dạng, ảnh từng trang được gửi tới dịch vụ mô hình AI SoCLaaS (NUS). Việc xoá ở đây áp dụng cho hệ thống của bản xem trước, không áp dụng cho dữ liệu phía dịch vụ đó.",
];
