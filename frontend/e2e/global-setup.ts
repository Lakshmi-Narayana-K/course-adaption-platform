import { execFileSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

/** Fresh demo matrix before Playwright (adaptation queue, awaiting review, etc.). */
export default function globalSetup() {
  const frontendDir = path.dirname(fileURLToPath(import.meta.url));
  const repoRoot = path.join(frontendDir, "..", "..");
  const python = path.join(repoRoot, "backend", ".venv", "bin", "python");
  execFileSync(python, ["manage.py", "seed_demo_data", "--reset"], {
    cwd: path.join(repoRoot, "backend"),
    stdio: "inherit",
    env: { ...process.env, DJANGO_SETTINGS_MODULE: "config.settings" },
  });
}