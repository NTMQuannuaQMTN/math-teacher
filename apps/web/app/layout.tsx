import type { Metadata, Viewport } from "next";
import { cookies } from "next/headers";
import type { ReactNode } from "react";
import { SessionGate } from "@/components/SessionGate";
import { SiteHeader } from "@/components/SiteHeader";
import { SESSION_COOKIE } from "@/lib/server/gateway";
// Imported from JS, not with @import in globals.css: there Tailwind's PostCSS plugin inlines it without rebasing its
// relative url(fonts/KaTeX_*.woff2), so the Worker (vinext/Vite) build emitted no KaTeX fonts and every font request
// 404ed. Imported here, both Next.js and Vite resolve the fonts next to the package's CSS and emit them.
import "katex/dist/katex.min.css";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Trợ lý Toán chuyên", template: "%s · Trợ lý Toán chuyên" },
  description:
    "Bản xem trước cho học sinh lớp 9 ôn thi vào lớp 10 chuyên Toán: tải đề, nhận dạng từng câu và công thức, rồi kiểm tra lại.",
};

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default async function RootLayout({ children }: { children: ReactNode }) {
  const turnstileSiteKey = process.env.NEXT_PUBLIC_TURNSTILE_SITE_KEY ?? "";
  // Only whether the httpOnly session cookie is present (never its value): first-time visitors get the landing in
  // the server-rendered HTML, returning visitors skip it while their session is confirmed.
  const hasSessionCookie = (await cookies()).has(SESSION_COOKIE);
  return (
    <html lang="vi">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="" />
        <link
          rel="stylesheet"
          href="https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;500;600;700&display=swap"
        />
      </head>
      <body className="min-h-screen antialiased">
        <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded focus:bg-white focus:px-3 focus:py-2">
          Bỏ qua đến nội dung chính
        </a>
        <SiteHeader />
        <main id="main" className="mx-auto w-full max-w-6xl px-4 pb-16 pt-6 sm:px-6">
          <SessionGate turnstileSiteKey={turnstileSiteKey} hasSessionCookie={hasSessionCookie}>{children}</SessionGate>
        </main>
      </body>
    </html>
  );
}
