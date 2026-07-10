import { defineConfig } from '@playwright/test';

// End-to-end: fresh backend on :8010 (empty temp DB), vite dev server on :5183
// proxying /api to it. One flow: import a synthetic statement, check the
// calendar, open a day drawer.
export default defineConfig({
  testDir: './tests',
  timeout: 60_000,
  use: {
    baseURL: 'http://localhost:5183',
    // Use the system-provided Chromium when the exact Playwright-pinned build
    // isn't downloaded (e.g. offline/sandboxed environments).
    launchOptions: process.env.PLAYWRIGHT_CHROMIUM_PATH
      ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_PATH }
      : undefined,
  },
  webServer: [
    {
      command:
        'cd ../backend && rm -rf ./e2e-data && DATABASE_URL=sqlite:///./e2e-data/e2e.sqlite .venv/bin/uvicorn app.main:app --port 8010',
      url: 'http://localhost:8010/api/health',
      reuseExistingServer: false,
      timeout: 30_000,
    },
    {
      command: 'cd ../frontend && VITE_API_PROXY=http://localhost:8010 npm run dev -- --port 5183 --strictPort',
      url: 'http://localhost:5183',
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
});
