import { defineConfig, devices } from "@playwright/test";

// Local rehearsal of the free-preview chain against servers that are ALREADY running (no webServer here):
// browser → preview Worker (`vite preview`, workerd) → API container. Set PREVIEW_BASE_URL. The browser can reach
// loopback only: every other host fails DNS and the proxy is a dead port, so nothing leaves the machine.
export default defineConfig({
  testDir: "./e2e",
  timeout: Number(process.env.PREVIEW_TEST_TIMEOUT_MS ?? 180_000),
  expect: { timeout: Number(process.env.PREVIEW_EXPECT_TIMEOUT_MS ?? 5_000) },
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: process.env.PREVIEW_BASE_URL ?? "http://127.0.0.1:4173",
    trace: "off",
    launchOptions: {
      args: [
        "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost",
        "--proxy-server=http://127.0.0.1:9",
      ],
    },
  },
  projects: [{ name: "desktop", use: { ...devices["Desktop Chrome"] } }],
});
