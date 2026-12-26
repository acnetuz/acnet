import { defineConfig, devices } from "@playwright/test";
import { SITE_URL, WEBAPP_URL } from "./tests/urls";

const CI = !!process.env.CI;

export default defineConfig({
  testDir: "./tests",
  testMatch: /.*\.spec\.ts/,
  fullyParallel: true,
  forbidOnly: CI,
  retries: CI ? 1 : 0,
  workers: CI ? 1 : undefined,
  reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]],
  outputDir: "test-results",
  updateSnapshots: CI ? "missing" : "none",
  snapshotPathTemplate: "{testDir}/../__screenshots__/{testFilePath}/{arg}{-projectName}{-snapshotSuffix}{ext}",
  use: {
    trace: "retain-on-failure",
  },
  projects: [
    {
      name: "mobile",
      use: {
        ...devices["Desktop Chrome"],
        browserName: "chromium",
        viewport: { width: 375, height: 812 },
        isMobile: true,
        hasTouch: true,
        deviceScaleFactor: 2,
      },
    },
    {
      name: "desktop",
      use: {
        ...devices["Desktop Chrome"],
        browserName: "chromium",
        viewport: { width: 1280, height: 800 },
      },
    },
  ],
  webServer: [
    {
      command: "cd ../webapp && VITE_MOCK=1 bunx vite --port 5174 --strictPort --bypass-lock",
      url: WEBAPP_URL,
      reuseExistingServer: !CI,
      timeout: 120_000,
    },
    {
      command: "cd ../site && bun run build:only && bunx astro preview --port 4321",
      url: SITE_URL,
      reuseExistingServer: !CI,
      timeout: 300_000,
    },
  ],
});
