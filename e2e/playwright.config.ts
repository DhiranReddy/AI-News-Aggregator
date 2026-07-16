import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  timeout: 30000,
  retries: 1,
  use: {
    baseURL: process.env.BASE_URL || "http://localhost:5174",
    trace: "on-first-retry",
    screenshot: "only-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
  webServer: [
    {
      command:
        "cd /Applications/Projects/AI-News-Aggregator && .venv/bin/python -m uvicorn src.api.server:app --host 0.0.0.0 --port 8000",
      port: 8000,
      timeout: 15000,
      reuseExistingServer: true,
    },
    {
      command:
        "cd /Applications/Projects/AI-News-Aggregator/frontend && npx vite --port 5174 --host",
      port: 5174,
      timeout: 15000,
      reuseExistingServer: true,
    },
  ],
});