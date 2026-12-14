/**
 * Dashboard v3 widgets + Rollouts CSV export smoke (CSI).
 * APP_URL=http://127.0.0.1:5174 node qa/qa-dashboard-rollouts.js
 */
const { connect } = require("./e2e-lib");

(async () => {
  const page = await connect();
  const issues = [];
  try {
    await page.login("demo_csi");
    await page.go("/dashboard", 2500);
    const dash = await page.ev(`(() => {
      const t = document.body.textContent || "";
      return {
        header: document.querySelector("h1")?.textContent?.trim(),
        waitingCsi: t.includes("Waiting on the CSI Head"),
        sla: t.includes("Edit SLA compliance"),
        live: t.includes("Live rollouts"),
        heatmap: t.includes("Rollouts by university"),
        slotSection: t.includes("Slot feasibility"),
        delivery: t.includes("Post-approval delivery pipeline"),
      };
    })()`);
    if (dash.header !== "Dashboard") issues.push("dashboard h1 not Dashboard");
    if (!dash.waitingCsi || !dash.sla || !dash.live) issues.push("dashboard missing core stat cards");
    if (!dash.heatmap) issues.push("dashboard missing rollouts by university chart");
    if (!dash.slotSection) issues.push("dashboard missing slot-related section (v3 widget)");
    if (!dash.delivery) issues.push("dashboard missing delivery/post-approval pipeline section");

    await page.go("/rollouts", 2000);
    const exportBtn = await page.ev(
      `[...document.querySelectorAll("button")].map(b=>b.textContent.trim()).find(t=>t.includes("Export CSV"))`,
    );
    if (!exportBtn) issues.push("CSI rollouts: Export CSV button not visible");
    else {
      const clicked = await page.click("Export CSV", 800);
      if (clicked?.startsWith("MISSING") || clicked === "DISABLED") {
        issues.push("Export CSV click failed: " + clicked);
      } else console.log("PASS: Export CSV clicked");
    }

    const tableCols = await page.ev(`[...document.querySelectorAll("thead th")].map(th=>th.textContent.trim()).filter(Boolean)`);
    const wantCols = ["LTP", "Resources"];
    for (const w of wantCols) {
      if (!tableCols.some((c) => c.includes(w))) issues.push(`rollouts table missing column matching "${w}" (cols: ${tableCols.join(", ")})`);
    }

    if (issues.length) {
      console.log("DASHBOARD/ROLLOUTS ISSUES:", issues);
      process.exit(1);
    }
    console.log("DASHBOARD + ROLLOUTS CSV SMOKE OK");
  } finally {
    page.close();
  }
})();