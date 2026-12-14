/**
 * QA: MRU admin approves first rollout in "Awaiting university review" → CSI handover.
 * Mutates DB. run-all.js re-seeds before this step; standalone: seed_demo_data --reset first.
 */
const { connect } = require("./e2e-lib");

(async () => {
  const page = await connect();
  const issues = [];
  try {
    await page.login("demo_univ_mru");
    await page.go("/rollouts?status=awaiting_university_review", 1800);
    const pick = await page.ev(`(() => {
      const row = [...document.querySelectorAll("tbody tr")].find((tr) =>
        tr.querySelector('a[href^="/rollouts/"]'),
      );
      if (!row) return null;
      return {
        href: row.querySelector('a[href^="/rollouts/"]')?.getAttribute("href"),
        label: row.textContent.replace(/\\s+/g, " ").trim().slice(0, 80),
      };
    })()`);
    if (!pick?.href) {
      console.error(
        "No MRU rollout in 'Awaiting university review'. Restore seed:\n" +
          "  cd backend && source .venv/bin/activate && python manage.py seed_demo_data --reset",
      );
      process.exit(1);
    }
    const href = pick.href;
    const courseLabel = pick.label;

    await page.go(href, 2000);
    const beforeApprove = await page.ev(`document.body.textContent.includes("Awaiting university review")`);
    if (!beforeApprove) issues.push(`MRU rollout detail not in awaiting university review (${courseLabel})`);

    const clickApprove = await page.click("Approve", 1200);
    if (clickApprove?.startsWith("MISSING")) {
      issues.push("Approve button: " + clickApprove);
    } else {
      await page.fill("Note (optional)", "QA sign-off — odd semester approved.");
      await page.click("Confirm", 2000);
      const after = await page.ev(
        `document.body.textContent.includes("Approved by university")`,
      );
      if (!after) issues.push("After approve, status pill does not show Approved by university");
      else console.log(`PASS: MRU approved rollout in browser (${courseLabel})`);
    }

    await page.login("demo_csi");
    await page.go(href, 1500);
    const handover = await page.buttons();
    if (!handover.some((t) => /Hand over to content team/i.test(t))) {
      issues.push("CSI does not see Hand over to content after MRU approve: " + handover.join(" | "));
    } else console.log("PASS: CSI sees hand over to content team after university approval");

    if (page.problems.length) console.log("Network/console:", page.problems);
    if (issues.length) {
      console.log("ISSUES:", issues);
      process.exit(1);
    }
    console.log("GREEN PATH SLICE (univ approve → CSI handover ready) OK");
  } finally {
    page.close();
  }
})();