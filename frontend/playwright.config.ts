import path from "node:path";
import { tmpdir } from "node:os";
import { defineConfig } from "@playwright/test";

const backend = path.resolve(import.meta.dirname, "../backend");
export const python = path.resolve(import.meta.dirname, "../../.venv/Scripts/python.exe");
// Everything the test touches is separate from development data.
export const env = {
  ...(process.env as Record<string, string>),
  RELIEFOPS_DATABASE_URL: "postgresql+psycopg://reliefops@localhost:5432/reliefops_test",
  RELIEFOPS_STORAGE_DIR: path.join(tmpdir(), "reliefops-e2e-evidence"),
  RELIEFOPS_LLM_PROVIDER: "fake",
  API_PORT: "8010",
  RELIEFOPS_LOGINS_PER_MINUTE: "100",
};

export default defineConfig({
  testDir: "e2e",
  workers: 1,
  use: { baseURL: "http://localhost:5199", channel: "msedge" },
  webServer: [
    {
      command: `"${python}" -m uvicorn app.main:app --port 8010 --no-access-log`,
      cwd: backend, env, url: "http://127.0.0.1:8010/health", reuseExistingServer: false,
    },
    { command: "npx vite --port 5199 --strictPort", env, url: "http://localhost:5199", reuseExistingServer: false },
  ],
});
