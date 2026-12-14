/**
 * Document viewer + notification bell smoke.
 * APP_URL=http://127.0.0.1:5174 node qa/qa-docs-notifications.js
 */
const { connect } = require("./e2e-lib");

(async () => {
  const page = await connect();
  const issues = [];
  try {
    await page.login("demo_csi");
    await page.go("/courses", 1800);
    const courseHref = await page.ev(
      `document.querySelector('a[href^="/courses/"]')?.getAttribute("href")`,
    );
    if (!courseHref) {
      issues.push("no course link on /courses");
    } else {
      await page.go(courseHref, 2000);
      const viewBtn = await page.ev(
        `[...document.querySelectorAll("button")].map(b=>b.textContent.trim()).find(t=>/^View$/i.test(t)||t.includes("View document"))`,
      );
      const timelineView = await page.click("View", 1500);
      if (timelineView?.startsWith("MISSING")) {
        issues.push("course detail: cannot click View on a version — " + timelineView.slice(0, 120));
      } else {
        const modal = await page.ev(
          `document.body.textContent.includes("Compare") || document.body.textContent.includes("Document") || !!document.querySelector("[role=dialog]")`,
        );
        if (!modal) issues.push("document viewer did not open after View");
        else {
          await page.click("Close", 600);
          console.log("PASS: document viewer opened from course detail");
        }
      }
    }

    await page.go("/rollouts", 1500);
    const bell = await page.ev(`document.querySelector('button[aria-label^="Notifications"]') !== null`);
    if (!bell) issues.push("notification bell missing in layout");
    else {
      await page.ev(`document.querySelector('button[aria-label^="Notifications"]')?.click()`);
      await new Promise((r) => setTimeout(r, 800));
      const panel = await page.ev(`document.body.textContent.includes("Notifications")`);
      if (!panel) issues.push("notification dropdown did not open");
      else console.log("PASS: notification panel opens");
    }

    if (issues.length) {
      console.log("DOCS/NOTIFICATIONS ISSUES:", issues);
      process.exit(1);
    }
    console.log("DOCUMENT VIEWER + NOTIFICATIONS SMOKE OK");
  } finally {
    page.close();
  }
})();