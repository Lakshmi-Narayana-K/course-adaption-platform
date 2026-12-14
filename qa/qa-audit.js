/**
 * Senior QA persona audit — API + permission checks for every demo role.
 * Run from repo root: API_URL=http://127.0.0.1:8000 node qa/qa-audit.js
 */
const API = process.env.API_URL || "http://127.0.0.1:8000";
const APP = process.env.APP_URL || "http://127.0.0.1:5174";
const PASS = "demo1234";

const findings = [];
const note = (severity, area, msg) => findings.push({ severity, area, msg });

async function login(username) {
  const res = await fetch(`${API}/api/v1/auth/login/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password: PASS }),
  });
  if (!res.ok) throw new Error(`Login failed ${username}: ${res.status}`);
  const { token } = await res.json();
  return token;
}

async function api(token, path, opts = {}) {
  const res = await fetch(`${API}/api/v1${path}`, {
    ...opts,
    headers: {
      Authorization: `Token ${token}`,
      "Content-Type": "application/json",
      ...(opts.headers || {}),
    },
  });
  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = text;
  }
  return { status: res.status, data };
}

const PERSONAS = [
  { user: "demo_csi", role: "CSI Coordinator (Priya)" },
  { user: "demo_csi_head", role: "CSI Head (Anitha)" },
  { user: "demo_csi2", role: "CSI Coordinator (Karthik)" },
  { user: "demo_platform_admin", role: "Platform Admin" },
  { user: "demo_content", role: "Content Team (Deepa)", globalAudit: 403 },
  { user: "demo_content2", role: "Content Team (Vikram)", globalAudit: 403 },
  { user: "demo_program_ops", role: "Program Ops (Sanjay)", globalAudit: 403 },
  { user: "demo_univ_aur", role: "University Admin (AUR)" },
  { user: "demo_univ_cdu", role: "University Admin (CDU)" },
  { user: "demo_univ_mru", role: "University Admin (MRU)" },
  { user: "demo_univ_aur_faculty", role: "University Member (AUR faculty)" },
];

(async () => {
  console.log("=== Course Adaptation QA Persona Audit ===\n");

  for (const persona of PERSONAS) {
    const { user, role, globalAudit } = persona;
    const token = await login(user);
    const me = await api(token, "/auth/me/");
    const perms = me.data?.permissions || [];
    const rollouts = await api(token, "/rollouts/");
    const dashboards = await api(token, "/dashboard/");
    const calendars = await api(token, "/term-calendars/");
    const audit = await api(token, "/audit-logs/?limit=5");
    const teams = await api(token, "/content-teams/");

    const rolloutCount = Array.isArray(rollouts.data) ? rollouts.data.length : -1;
    const hasInternal = perms.includes("view_internal");
    const hasDashboard = perms.includes("view_dashboard");

    console.log(`--- ${role} (${user}) ---`);
    console.log(`  rollouts: ${rolloutCount}, view_internal: ${hasInternal}, view_dashboard: ${hasDashboard}`);
    console.log(`  dashboard: ${dashboards.status}, term-calendars: ${calendars.status}, audit-logs: ${audit.status}`);
    if (globalAudit != null && audit.status !== globalAudit) {
      note("HIGH", "RBAC", `${user} global audit-logs expected ${globalAudit}, got ${audit.status}`);
    }

    if (user.startsWith("demo_univ_") && calendars.status === 200) {
      note("HIGH", "Security", `${user} can read term-calendars (${calendars.status}) — universities should be 403.`);
    }
    if (user.startsWith("demo_univ_") && hasInternal) {
      note("CRITICAL", "Security", `${user} has view_internal permission.`);
    }
    if (user === "demo_content" && rolloutCount > 0) {
      const teamsOnRollouts = new Set(
        rollouts.data.map((r) => r.content_team?.name).filter(Boolean),
      );
      if (teamsOnRollouts.size > 1) {
        note("MEDIUM", "Content scoping", `demo_content sees multiple content teams: ${[...teamsOnRollouts].join(", ")}`);
      }
    }
    if (user === "demo_program_ops" && rolloutCount > 0) {
      const notOpsOrLive = rollouts.data.filter(
        (r) => !["with_program_ops", "live", "csi_sequence_review", "with_content_team"].includes(r.status),
      );
      if (notOpsOrLive.length > 5) {
        note("LOW", "Program Ops noise", `Program Ops sees ${notOpsOrLive.length} rollouts not in delivery phases (may be OK for visibility).`);
      }
    }
    if (hasDashboard && dashboards.status !== 200) {
      note("HIGH", "Dashboard", `${user} has view_dashboard but GET /dashboard/ returned ${dashboards.status}`);
    }
    if (!hasDashboard && dashboards.status === 200) {
      note("MEDIUM", "Dashboard", `${user} lacks view_dashboard but dashboard returned 200`);
    }
  }

  // Cross-persona: university cannot see pre-send rollout
  const csiTok = await login("demo_csi");
  const aurTok = await login("demo_univ_aur");
  const allCsi = await api(csiTok, "/rollouts/?status=preparing_for_university");
  const prep = (allCsi.data || []).find((r) => r.university.code === "MRU");
  if (prep) {
    const aurDetail = await api(aurTok, `/rollouts/${prep.id}/`);
    if (aurDetail.status === 200) {
      note("CRITICAL", "University masking", `AUR can see MRU prep rollout ${prep.id} — should 404.`);
    } else if (aurDetail.status !== 404) {
      note("MEDIUM", "University masking", `AUR prep rollout access: ${aurDetail.status} (expected 404)`);
    }
  }

  // Slot overflow does not block handover (business rule?)
  const csi2Tok = await login("demo_csi2");
  const overflow = await api(csi2Tok, "/rollouts/?slot_status=overflow");
  if (Array.isArray(overflow.data) && overflow.data.length) {
    const r = overflow.data[0];
    const detail = await api(csi2Tok, `/rollouts/${r.id}/`);
    const actions = detail.data?.available_actions?.map((a) => a.action) || [];
    if (r.status === "csi_sequence_review" && actions.includes("hand_over_to_program_ops")) {
      note(
        "QUESTION",
        "Slot policy",
        `Rollout ${r.university?.code || ""}·${r.course?.code || ""} is slot OVERFLOW but can still 'hand_over_to_program_ops'. Is that intentional?`,
      );
    }
  }

  // learning.ccbp on seeded rollouts with prod seq
  const withSeq = await api(csiTok, "/rollouts/");
  const missingLp = (withSeq.data || []).filter(
    (r) => r.prod_sequence_url && !r.learning_portal_url && r.status !== "live",
  );
  if (missingLp.length > 3) {
    note(
      "LOW",
      "Data hygiene",
      `${missingLp.length} rollouts have Prod Sequence URL but no learning.ccbp URL in DB (seed/backfill gap for demo).`,
    );
  }

  // University sees approval_reference but not prod seq
  const aurRollouts = await api(aurTok, "/rollouts/");
  const withApproval = (aurRollouts.data || []).find((r) => r.approval_reference_url);
  const withProdLeaked = (aurRollouts.data || []).find((r) => r.prod_sequence_url);
  if (withProdLeaked?.prod_sequence_url) {
    note("CRITICAL", "University masking", "University list exposes prod_sequence_url");
  }

  console.log("\n=== FINDINGS ===");
  const order = { CRITICAL: 0, HIGH: 1, MEDIUM: 2, LOW: 3, QUESTION: 4 };
  findings.sort((a, b) => order[a.severity] - order[b.severity]);
  for (const f of findings) console.log(`[${f.severity}] ${f.area}: ${f.msg}`);
  if (!findings.length) console.log("(No automated security/scoping issues detected)");

  console.log("\n=== FLOW COVERAGE (seed state — manual browser still required) ===");
  console.log(`
Green path stages present in seed:
  awaiting_csi_head → changes_requested → awaiting_univ → edits_requested → approved
  → with_content_team → csi_sequence_review → with_program_ops → live
Run pytest: test_api_flow, test_content_team, test_v3_visibility for API golden paths.
`);

  process.exit(findings.some((f) => f.severity === "CRITICAL") ? 1 : 0);
})().catch((e) => {
  console.error(e);
  process.exit(1);
});