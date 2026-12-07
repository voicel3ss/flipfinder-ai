import { expect, test } from "@playwright/test";

test("inspect a marketplace fixture and import a local offer", async ({
  page,
}) => {
  await page.goto("/#Marketplace%20Scanner");
  await page.getByLabel("Data workspace").selectOption("personal");
  await expect(
    page.getByRole("heading", { name: "Marketplace Scanner" }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: /^Manage / })).toHaveCount(16);
  await page
    .getByRole("button", { name: "Manage StockX", exact: true })
    .click();
  await page.getByRole("button", { name: "Test synthetic fixture" }).click();
  await expect(page.locator("pre")).toContainText('"highest_bid": "132"');
  const file = {
    name: "offers.json",
    mimeType: "application/json",
    buffer: Buffer.from(
      JSON.stringify([
        {
          listing_id: "browser-sample",
          currency: "USD",
          title: "Browser fixture sneaker",
          lowestAsk: 62,
          availability: "available",
        },
      ]),
    ),
  };
  await page.locator("input[type=file]").setInputFiles(file);
  await expect(page.getByRole("dialog").getByRole("status")).toContainText(
    "1 added",
  );
  await page.locator("input[type=file]").setInputFiles(file);
  await expect(page.getByRole("dialog").getByRole("status")).toContainText(
    "1 unchanged",
  );
});
