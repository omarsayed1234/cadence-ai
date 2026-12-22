import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./tests/e2e",
  workers: 1,
  timeout: 120000,
  use: {
    baseURL: "http://127.0.0.1:3000",
    viewport: { width: 1440, height: 1050 },
    headless: true,
    launchOptions: { args: ["--use-fake-device-for-media-stream"] },
    channel: process.env.PLAYWRIGHT_CHANNEL || "chrome",
  },
  reporter: [
    ["list"],
    ["json", { outputFile: "../docs/browser-test-results.json" }],
  ],
});
