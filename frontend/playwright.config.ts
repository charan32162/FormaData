import { defineConfig } from "@playwright/test";

// Isolated localhost ports. Refuse to reuse a server with unknown AI settings.
const ui = "http://127.0.0.1:5178";
const api = "http://127.0.0.1:8018";

export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  reporter: [["list"],["./complete.ts"]],
  outputDir: "node_modules/.tmp/phase-a",
  use: { baseURL: ui, channel: process.env.PW_CHANNEL || undefined },
  webServer: [
    {
      command: "python -m uvicorn app.main:app --host 127.0.0.1 --port 8018",
      cwd: "../backend",
      env: { AI_PROVIDER: "mock", AI_API_KEY: "", CORS_ORIGINS: ui },
      url: api + "/api/health",
    },
    {
      command: "npm run dev -- --host 127.0.0.1 --port 5178 --strictPort",
      env: { VITE_API_URL: api },
      url: ui,
    },
  ],
});
