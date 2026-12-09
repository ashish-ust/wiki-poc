import { execFileSync } from "node:child_process";
import { E2E_BACKEND_ENV, E2E_ROOT, E2E_USER } from "../playwright.config";

/** Create the e2e admin user in the throwaway data dir with `wiki-admin create-user`. */
export default function globalSetup(): void {
  execFileSync(
    "uv",
    [
      "run",
      "wiki-admin",
      "create-user",
      "--email",
      E2E_USER.email,
      "--name",
      E2E_USER.name,
      "--admin",
    ],
    {
      cwd: E2E_ROOT,
      env: { ...process.env, ...E2E_BACKEND_ENV, WIKI_PASSWORD: E2E_USER.password },
      stdio: "inherit",
    },
  );
}
