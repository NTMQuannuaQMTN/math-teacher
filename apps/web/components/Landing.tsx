// Shown to visitors without a session, before (and independently of) the Turnstile check: what the preview is, what
// it does not do yet, and why verification is needed. Rendered on the server, so it is readable without scripts and
// without passing the challenge. Keep the copy in step with README "Status" — promise solving only in a build that
// ships it (lib/features.ts), and never tutoring or geometry in the preview.
import type { ReactNode } from "react";
import { PREVIEW_SOLVING } from "@/lib/features";
import { RETENTION_TITLE_VI, RETENTION_VI } from "@/lib/retention";

const STEPS = [
  {
    title: "Tải đề lên",
    body: "Ảnh chụp (JPG, PNG, WebP) hoặc tệp PDF của đề thi vào lớp 10 chuyên Toán.",
  },
  {
    title: "Nhận dạng tự động",
    body: "Hệ thống tách từng câu, chuyển công thức sang LaTeX và đánh dấu những chỗ đọc chưa rõ.",
  },
  {
    title: "Bạn kiểm tra lại",
    body: "Đối chiếu với ảnh gốc, sửa chỗ sai, gắn chủ đề rồi xác nhận từng câu. Đề đã kiểm tra là nguồn đáng tin để ôn luyện.",
  },
];

const NOT_YET = [
  PREVIEW_SOLVING
    ? "Lời giải mới có cho đại số, số học và tổ hợp; chưa có hình học, hướng dẫn tự làm bài hay hình vẽ tự động. Mỗi lời giải ghi rõ “Đã kiểm chứng” hoặc “Tham khảo — chưa kiểm chứng đầy đủ”; hệ thống chỉ đưa ra lời giải khi không phát hiện lỗi, nhưng vẫn có thể sai. Số bài giải mỗi ngày có giới hạn."
    : "Chưa phải gia sư: chưa có lời giải được kiểm chứng, hướng dẫn giải từng bước hay hình vẽ hình học tự động. Phần này đang được phát triển.",
  "Nhận dạng có thể sai, nhất là với ảnh mờ, chữ viết tay và hình vẽ. Luôn đối chiếu với đề gốc trước khi xác nhận.",
  "Không có tài khoản: tài liệu chỉ gắn với phiên khách trên trình duyệt này và bị xoá khi phiên kết thúc (xem bên dưới).",
  "Số lượt tải đề và nhận dạng mỗi ngày có giới hạn, vì đây là bản xem trước miễn phí.",
];

export function Landing({ start }: { start: ReactNode }) {
  return (
    <div className="space-y-6">
      <section className="rounded-3xl bg-gradient-to-br from-brand to-indigo-600 p-6 text-white sm:p-10">
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-blue-100">
          Bản xem trước · Ôn thi vào lớp 10 chuyên Toán
        </p>
        <h1 className="mt-3 max-w-2xl text-3xl font-bold leading-tight sm:text-4xl">
          Đưa đề thi chuyên Toán vào máy, chính xác đến từng ký hiệu.
        </h1>
        <p className="mt-3 max-w-2xl text-blue-100">
          Dành cho học sinh lớp 9 ôn thi vào lớp 10 chuyên Toán. Bạn tải đề lên, hệ thống nhận dạng (OCR) từng câu và
          công thức, rồi bạn kiểm tra và xác nhận lại để có một bộ đề sạch, đúng như bản gốc.
        </p>
        <a
          href="#bat-dau"
          className="mt-6 inline-flex rounded-xl bg-white px-5 py-3 text-sm font-semibold text-brand shadow hover:bg-blue-50"
        >
          Bắt đầu
        </a>
      </section>

      <div className="grid gap-6 lg:grid-cols-[1fr_minmax(0,24rem)]">
        <div className="space-y-6">
          <section aria-labelledby="landing-how" className="rounded-2xl border border-line bg-paper p-6">
            <h2 id="landing-how" className="text-lg font-semibold">Cách hoạt động</h2>
            <ol className="mt-4 space-y-4">
              {STEPS.map((step, index) => (
                <li key={step.title} className="flex gap-3">
                  <span
                    aria-hidden
                    className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-brand-soft text-sm font-semibold text-brand"
                  >
                    {index + 1}
                  </span>
                  <span>
                    <span className="block font-medium">{step.title}</span>
                    <span className="text-sm text-muted">{step.body}</span>
                  </span>
                </li>
              ))}
            </ol>
          </section>

          <section aria-labelledby="landing-not-yet" className="rounded-2xl border border-line bg-paper p-6">
            <h2 id="landing-not-yet" className="text-lg font-semibold">Bản xem trước chưa làm được gì</h2>
            <ul className="mt-4 list-disc space-y-2 pl-5 text-sm text-muted">
              {NOT_YET.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </section>

          <section aria-labelledby="landing-retention" className="rounded-2xl border border-line bg-paper p-6">
            <h2 id="landing-retention" className="text-lg font-semibold">{RETENTION_TITLE_VI}</h2>
            <ul className="mt-4 list-disc space-y-2 pl-5 text-sm text-muted">
              {RETENTION_VI.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </section>
        </div>

        <section
          id="bat-dau"
          aria-labelledby="landing-start"
          className="h-fit scroll-mt-6 rounded-2xl border border-line bg-paper p-6 shadow-sm"
        >
          <h2 id="landing-start" className="text-lg font-semibold">Vì sao cần xác minh?</h2>
          <p className="mt-2 text-sm text-muted">
            Mỗi lần nhận dạng đề đều tốn chi phí chạy mô hình AI. Cloudflare Turnstile giúp chặn truy cập tự động để bản
            xem trước miễn phí không bị lạm dụng. Đọc trang này không cần xác minh; chỉ tạo phiên làm việc và tải đề mới
            cần. Không cần email hay mật khẩu: sau khi xác minh, trình duyệt này giữ một phiên khách.
          </p>
          <div className="mt-5">{start}</div>
        </section>
      </div>
    </div>
  );
}
