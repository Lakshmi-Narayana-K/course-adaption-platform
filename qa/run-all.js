/**
 * Run the full local QA stack (API + browser). Requires:
 * - Django on API_URL (default http://127.0.0.1:8000)
 * - Vite on APP_URL (default http://127.0.0.1:5174)
 * - Chrome with CDP on http://127.0.0.1:9333
 *
 * Usage (from repo root):
 *   node qa/run-all.js
 *   node qa/run-all.js --skip-green-path   # skips DB-mutating univ approve
 *   node qa/run-all.js --no-seed           # skip auto re-seed before green-path
 *
 * Green-path approves a seeded MRU rollout. run-all.js re-seeds immediately before
 * that step so a prior green-path (or manual approve) does not fail the suite.
 */
const { spawnSync } = require("child_process");
const path = require("path");
const fs = require("fs");

const QA_DIR = __dirname;
const REPO_ROOT = path.join(QA_DIR, "..");
const BACKEND = path.join(REPO_ROOT, "backend");
const API_URL = process.env.API_URL || "http://127.0.0.1:8000";
const APP_URL = process.env.APP_URL || "http://127.0.0.1:5174";
const skipGreen = process.argv.includes("--skip-green-path");
const noSeed = process.argv.includes("--no-seed");

function seedDemoData() {
  const venvPython = path.join(BACKEND, ".venv", "bin", "python");
  const python = process.env.QA_PYTHON || (fs.existsSync(venvPython) ? venvPython : "python");
  console.log("\n>>> seed_demo_data --reset (restore matrix before green-path)\n");
  const r = spawnSync(python, ["manage.py", "seed_demo_data", "--reset"], {
    cwd: BACKEND,
    stdio: "inherit",
    env: process.env,
  });
  if (r.status !== 0) {
    console.error("\nFAILED: seed_demo_data --reset");
    process.exit(r.status ?? 1);
  }
}

const steps = [
  { name: "qa-audit.js", api: true },
  { name: "qa-browser-personas.js", browser: true },
  { name: "qa-transactions.js", browser: true },
  { name: "qa-dashboard-rollouts.js", browser: true },
  { name: "qa-docs-notifications.js", browser: true },
];
if (!skipGreen) steps.push({ name: "qa-green-path.js", browser: true });

const env = { ...process.env, API_URL, APP_URL };

for (const step of steps) {
  if (step.name === "qa-green-path.js" && !noSeed) seedDemoData();
  console.log(`\n>>> ${step.name}\n`);
  const r = spawnSync("node", [path.join(QA_DIR, step.name)], {
    env,
    stdio: "inherit",
    cwd: REPO_ROOT,
  });
  if (r.status !== 0) {
    console.error(`\nFAILED: ${step.name} (exit ${r.status})`);
    process.exit(r.status ?? 1);
  }
}
console.log("\n>>> All QA steps passed.\n");