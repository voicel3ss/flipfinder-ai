import { expect, test } from "@playwright/test";
test("configuration, research, and local runtime pages", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/");
  for (const [nav, heading] of [
    ["Market Research", "Comparable sales"],
    ["Marketplace Connections", "Integration directory"],
    ["AI Performance", "Hardware diagnostics"],
    ["Settings", "Buying preferences"],
  ]) {
    await page.getByRole("button", { name: nav, exact: true }).click();
    await expect(
      page.getByRole("heading", { name: new RegExp(heading) }),
    ).toBeVisible();
  }
  await page.getByLabel("Dashboard theme").selectOption("Light");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await page.getByRole("button", { name: "Save preferences" }).click();
  await expect(page.getByRole("status")).toContainText(
    "Workspace preferences saved",
  );
  expect(errors).toEqual([]);
});
test("demo overview, navigation and responsive layout", async ({ page }) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Market overview" }),
  ).toBeVisible();
  await expect(page.locator(".kpi").first()).toContainText("120");
  await expect(page.locator(".productname")).toHaveCount(5);
  await page.screenshot({ path: "../docs/overview.png", fullPage: true });
  await page.getByRole("button", { name: "View all", exact: true }).click();
  await page.getByLabel("Opportunity layout").selectOption("cards");
  await expect(page.locator(".card").first()).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "Open navigation" }).click();
  await page.getByRole("button", { name: "Watchlists", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Brand library" }),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBeTruthy();
});
test("import completed evidence, evaluate, purchase and record realized profit", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByLabel("Data workspace").selectOption("personal");
  const run = test.info().repeatEachIndex;
  const title = "Trial " + run + " Workshop Jacket";
  const initial = await (await page.request.get("/api/dashboard?space=personal")).json();
  await page
    .getByRole("button", { name: "Manual Analyzer", exact: true })
    .click();
  const listing =
    "title,marketplace,asking_price,shipping,purchase_tax,buyer_fees,cleaning,brand,model,condition,size\n"+title+",eBay,35,8,3,0,4,Carhartt,Detroit Jacket,Good,M\n";
  const today = new Date().toLocaleDateString("en-CA");
  const values = Array.from({ length: 6 }, (_, i) => ({
    external_id: "browser-" + run + "-" + i,
    title,
    marketplace: "eBay",
    brand: "Carhartt",
    model: "Detroit Jacket",
    condition: "Good",
    size: "M",
    sale_price: 100,
    sale_date: today,
    verified: true,
  }));
  await page.getByLabel("Import listings file").setInputFiles({
    name: "items.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(listing),
  });
  await page
    .locator("section")
    .filter({
      has: page.getByRole("heading", { name: "Import listings", exact: true }),
    })
    .getByRole("button", { name: "Import file" })
    .click();
  await expect(page.getByText("1 created · 0 duplicates")).toBeVisible();
  await page.getByLabel("Import comparables file").setInputFiles({
    name: "sales.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(values)),
  });
  await page
    .locator("section")
    .filter({
      has: page.getByRole("heading", { name: "Import completed sales" }),
    })
    .getByRole("button", { name: "Import file" })
    .click();
  await expect(page.getByText("6 created · 0 duplicates")).toBeVisible();
  await page
    .getByRole("button", { name: "Opportunities", exact: true })
    .click();
  await page.getByRole("button", { name: new RegExp(title+" eBay") }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.locator(".detailmetrics")).toContainText("$100.00");
  await expect(dialog.locator(".detailmetrics")).toContainText("$32.00");
  await expect(dialog.locator(".detailmetrics")).toContainText("64%");
  await dialog
    .getByRole("button", { name: "Record purchase", exact: true })
    .click();
  await dialog.getByRole("button", { name: "Confirm purchase record" }).click();
  await expect(
    dialog.getByRole("button", { name: "Record purchase", exact: true }),
  ).toHaveCount(0);
  await dialog.getByLabel("Close", { exact: true }).click();
  await page.getByRole("button", { name: "Inventory", exact: true }).click();
  await page.getByRole("button", { name: "Record sale", exact: true }).click();
  await page.getByLabel("Actual sale price").fill("105");
  await page.getByLabel("Actual selling fees").fill("11");
  await page.getByLabel("Seller shipping expense").fill("8");
  await page.getByLabel("Other expenses").fill("1");
  await page.getByRole("button", { name: "Save sale", exact: true }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page
    .getByRole("button", { name: "Sales History", exact: true })
    .click();
  await expect(
    page.getByRole("row").filter({ hasText: title }).getByRole("cell", { name: "$35.00", exact: true }),
  ).toBeVisible();
  await expect(page.locator(".kpi").nth(1)).toContainText("$"+(Number(initial.realized_profit)+35));
});
