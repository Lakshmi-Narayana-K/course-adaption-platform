const { connect } = require("./e2e-lib");

(async () => {
  const page = await connect();
  const issues = [];
  try {
    await page.login("demo_csi");
    await page.go("/transactions", 2000);
    const csiOk = await page.ev(
      `document.body.textContent.includes("Transaction") && !!document.querySelector("table, [class*='table'], tbody")`,
    );
    if (!csiOk) issues.push("CSI /transactions: expected activity table");

    await page.login("demo_content");
    await page.go("/rollouts", 1800);
    const nav = await page.ev(
      `[...document.querySelectorAll("aside a[href]")].map(a=>a.getAttribute("href"))`,
    );
    if (nav.includes("/transactions")) issues.push("content sees Transactions nav");
    if (nav.includes("/dashboard")) issues.push("content sees Dashboard nav");

    await page.login("demo_program_ops");
    await page.go("/rollouts", 1800);
    const poNav = await page.ev(
      `[...document.querySelectorAll("aside a[href]")].map(a=>a.getAttribute("href"))`,
    );
    if (poNav.includes("/transactions")) issues.push("program_ops sees Transactions nav");

    if (issues.length) {
      console.log("TRANSACTIONS QA ISSUES:", issues);
      process.exit(1);
    }
    console.log("TRANSACTIONS RBAC (nav) OK — global audit API covered in qa-audit.js");
  } finally {
    page.close();
  }
})();