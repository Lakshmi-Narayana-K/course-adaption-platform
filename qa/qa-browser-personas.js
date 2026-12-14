const { connect, STORE } = require("./e2e-lib");
const APP = process.env.APP_URL || "http://127.0.0.1:5174";

const PERSONAS = [
  { user: "demo_csi", expectNav: ["/dashboard", "/transactions", "/rollouts", "/calendars"], forbiddenNav: [] },
  { user: "demo_csi_head", expectNav: ["/dashboard", "/approvals", "/rollouts"], forbiddenNav: ["/content", "/program-ops"] },
  { user: "demo_content", expectNav: ["/content", "/rollouts"], forbiddenNav: ["/dashboard", "/transactions", "/approvals"] },
  { user: "demo_program_ops", expectNav: ["/program-ops", "/rollouts"], forbiddenNav: ["/dashboard", "/transactions"] },
  { user: "demo_univ_aur", expectNav: ["/rollouts", "/courses"], forbiddenNav: ["/transactions", "/calendars", "/content"] },
  { user: "demo_univ_aur_faculty", expectNav: ["/rollouts"], forbiddenNav: ["/transactions"] },
];

(async () => {
  const issues = [];
  const page = await connect();
  try {
    for (const p of PERSONAS) {
      await page.login(p.user);
      await page.go("/rollouts", 1800);
      const nav = await page.ev(`(() => {
        const links = [...document.querySelectorAll("aside a[href]")].map(a => a.getAttribute("href"));
        const buttons = [...document.querySelectorAll("aside button, main button")].map(b => b.textContent.trim()).filter(Boolean).slice(0, 30);
        const approve = buttons.filter(t => /Approve|Request Edits|Hand over|Submit Prod/i.test(t));
        const title = document.querySelector("h1")?.textContent?.trim();
        return { links: [...new Set(links)], approve, title };
      })()`);
      console.log(`\n[${p.user}] h1=${nav.title} nav=${nav.links.join(", ")}`);
      if (nav.approve.length) console.log(`  action buttons visible: ${nav.approve.join(" | ")}`);

      for (const href of p.expectNav) {
        if (!nav.links.includes(href)) issues.push(`${p.user}: missing expected nav ${href}`);
      }
      for (const href of p.forbiddenNav) {
        if (nav.links.includes(href)) issues.push(`${p.user}: should NOT see nav ${href}`);
      }

      // University faculty: must not see Approve on awaiting review rollout
      if (p.user === "demo_univ_aur_faculty") {
        const href = await page.ev(`(() => {
          const row = [...document.querySelectorAll("tbody tr")].find(tr => tr.textContent.includes("Awaiting university"));
          return row?.querySelector('a[href^="/rollouts/"]')?.getAttribute("href");
        })()`);
        if (href) {
          await page.go(href, 1500);
          const acts = await page.buttons();
          if (acts.some((t) => /Approve/i.test(t))) {
            issues.push("demo_univ_aur_faculty: sees Approve on awaiting-university rollout (should be read-only)");
          }
        }
      }

      // CSI coordinator: any preparing rollout should show Send to university
      if (p.user === "demo_csi") {
        await page.go("/rollouts?status=preparing_for_university", 1800);
        const prepLink = await page.ev(`(() => {
          const row = [...document.querySelectorAll("tbody tr")].find(tr => tr.querySelector('a[href^="/rollouts/"]'));
          return row?.querySelector('a[href^="/rollouts/"]')?.getAttribute("href");
        })()`);
        if (!prepLink) console.log("  [info] no preparing rollout in table — skip Send-to-university check");
        else {
          await page.go(prepLink, 2000);
          const acts = await page.buttons();
          if (!acts.some((t) => /Send to university/i.test(t))) {
            issues.push(`demo_csi: prep rollout missing 'Send to university' (buttons: ${acts.slice(0, 12).join(", ")})`);
          } else console.log("  PASS: Send to university on preparing rollout");
        }
      }

      // Program Ops: queue should list with_program_ops only on /program-ops
      if (p.user === "demo_program_ops") {
        await page.go("/program-ops", 1500);
        const ready = await page.ev(`document.body.textContent.includes("Ready to load in TeachOS")`);
        const empty = await page.ev(`document.body.textContent.includes("Nothing waiting")`);
        if (!ready && !empty) issues.push("demo_program_ops: program-ops page layout unexpected");
      }
    }

    console.log("\n=== BROWSER PERSONA ISSUES ===");
    if (issues.length) issues.forEach((i) => console.log(" -", i));
    else console.log("None detected in nav/role smoke checks");

    if (page.problems.length) {
      console.log("\nConsole/network noise (last persona only):", page.problems.slice(-5));
    }
  } finally {
    page.close();
  }
})();