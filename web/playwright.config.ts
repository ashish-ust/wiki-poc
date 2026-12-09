import { defineConfig, devices } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { join, resolve } from "node:path";

/**
 * End-to-end tests against the real local runtime: FastAPI on :8010 with a throwaway
 * data dir (hash embedder, extractive answers, so no models or keys are needed) and the
 * Vite dev server on :5174 proxying /api to it.
 */
const root = resolve(import.meta.dirname, "..");
// Workers re-evaluate this file; keep the data dir chosen by the main process.
process.env.WIKI_E2E_DATA_DIR ??= join(
  import.meta.dirname,
  ".e2e-data",
  `run-${String(Date.now())}`,
);
const dataDir = process.env.WIKI_E2E_DATA_DIR;
mkdirSync(dataDir, { recursive: true });

export const E2E_USER = {
  email: "e2e@example.com",
  password: "e2e-password-123",
  name: "E2E Admin",
};
const API_PORT = 8010;
const WEB_PORT = 5174;

const backendEnv: Record<string, string> = {
  WIKI_RUNTIME: "local",
  WIKI_DATA_DIR: dataDir,
  WIKI_EMBEDDER: "hash",
  WIKI_DEFAULT_MODEL: "extractive",
  WIKI_RUN_INDEXER: "true",
  WIKI_RATE_LIMIT_PER_MINUTE: "0",
  WIKI_LOG_JSON: "false",
  WIKI_ADMIN_EMAILS: E2E_USER.email,
  UV_SYSTEM_CERTS: "1",
};

export default defineConfig({
  testDir: "e2e",
  timeout: 90_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["github"], ["html", { open: "never" }]] : [["list"]],
  globalSetup: "./e2e/global-setup.ts",
  use: {
    baseURL: `http://localhost:${String(WEB_PORT)}`,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: `uv run uvicorn app.main:create_app --factory --port ${String(API_PORT)} --host 127.0.0.1`,
      cwd: root,
      url: `http://127.0.0.1:${String(API_PORT)}/api/v1/health`,
      env: backendEnv,
      reuseExistingServer: false,
      timeout: 180_000,
      stdout: "ignore",
      stderr: "pipe",
    },
    {
      command: `npm run dev -- --port ${String(WEB_PORT)} --strictPort`,
      cwd: import.meta.dirname,
      url: `http://localhost:${String(WEB_PORT)}`,
      env: { WIKI_API_URL: `http://127.0.0.1:${String(API_PORT)}` },
      reuseExistingServer: false,
      timeout: 120_000,
    },
  ],
});

export const E2E_BACKEND_ENV = backendEnv;
export const E2E_ROOT = root;
