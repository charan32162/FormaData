import { expect, test, type Page } from "@playwright/test";
import { readFile } from "node:fs/promises";

const sample = "../demo/product_inventory_messy.csv";

async function openUpload(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: "New data job" }).click();
}

async function loadDemo(page: Page) {
  await openUpload(page);
  await page.locator("input[type=file]").setInputFiles(sample);
  await expect(page.getByLabel("Source column for Unit price")).toHaveValue("MRP");
}

async function approve(page: Page) {
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Approve & clean" }).click();
}

test("demo, explicit review, both previews and all downloads", async ({ page }) => {
  await loadDemo(page);
  await expect(page.getByRole("button", { name: "Approve & clean" })).toBeDisabled();
  await page.getByRole("button", { name: /Upload & profile/ }).click();
  await expect(page.getByRole("cell", { name: "Unchecked" })).toHaveCount(3);
  await page.getByRole("button", { name: /Review mapping/ }).click();
  const submission = page.waitForRequest("**/api/process");
  await approve(page);
  const { mappings } = (await submission).postDataJSON();
  expect(mappings).toHaveLength(4);
  expect(mappings.every((m: { approved: boolean }) => m.approved === true)).toBe(true);
  await expect(page.getByText("5 rejected values preserved")).toBeVisible();
  await expect(page.getByText(/Review currency before/)).toBeVisible();
  for (const tab of ["Cleaned data", "Original data"]) {
    await page.getByRole("button", { name: new RegExp(tab) }).click();
    const preview = page.locator(".preview-card");
    await expect(preview.getByRole("cell", { name: "Review", exact: true })).toHaveCount(3);
    await expect(preview.getByRole("cell", { name: "Valid", exact: true })).toHaveCount(1);
    await expect(preview.getByRole("row").filter({ hasText: "Reading Chair" })).toContainText("Review");
  }
  for (const name of ["Download cleaned CSV", "Validation report", "Quarantine CSV", "JSON"]) {
    const pending = page.waitForEvent("download");
    await page.getByRole("link", { name, exact: true }).click();
    const download = await pending;
    const text = await readFile(await download.path(), "utf8");
    if (name === "Download cleaned CSV") {
      expect(text.trim().split(/\r?\n/)).toHaveLength(5);
      expect(text).toContain("Desk Lamp,,1200.00,8,2024-01-03,$");
    } else if (name === "Validation report") {
      expect(JSON.parse(text).summary).toMatchObject({ total_rows: 4, exported_rows: 4, accepted_rows: 1, quarantined_rows: 3 });
    } else if (name === "JSON") {
      expect(JSON.parse(text)).toHaveLength(5);
    } else {
      expect(text).toContain("AMBIGUOUS_DATE");
      expect(text).toContain("not available");
    }
  }
  await page.getByRole("button", { name: "Overview" }).click();
  await expect(page.getByText("69%")).toBeVisible();
});

test("mapping edits invalidate approval and remove stale exports", async ({ page }) => {
  await loadDemo(page);
  await approve(page);
  await expect(page.getByText("Cleaning complete")).toBeVisible();
  await page.getByRole("button", { name: /Review mapping/ }).click();
  await page.getByLabel("Source column for Unit price").selectOption("");
  await expect(page.getByRole("button", { name: /Clean & validate/ })).toBeDisabled();
  await expect(page.getByRole("link", { name: "Download cleaned CSV" })).toHaveCount(0);
  await expect(page.getByRole("checkbox")).not.toBeChecked();
  await approve(page);
  await expect(page.getByText("4 rejected values preserved")).toBeVisible();
  await expect(page.locator(".preview-card")).not.toContainText("1200.00");
});

test("a late process response cannot restore an edited result", async ({ page }) => {
  await loadDemo(page);
  let release!: () => void;
  const gate = new Promise<void>(resolve => { release = resolve; });
  await page.route("**/api/process", async route => {
    const response = await route.fetch();
    await gate;
    await route.fulfill({ response });
  });
  const request = page.waitForRequest("**/api/process");
  await approve(page);
  await request;
  await page.getByLabel("Source column for Unit price").selectOption("");
  const response = page.waitForResponse("**/api/process");
  release();
  await (await response).finished();
  await expect(page.getByLabel("Source column for Unit price")).toHaveValue("");
  await expect(page.getByRole("button", { name: /Clean & validate/ })).toBeDisabled();
  await expect(page.getByRole("link", { name: "Download cleaned CSV" })).toHaveCount(0);
});

test("mobile sample and exact numeric rendering", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openUpload(page);
  await expect(page.getByRole("link", { name: /sample supplier/ })).toBeVisible();
  await page.locator("input[type=file]").setInputFiles("../backend/eval/golden/challenge_03.csv");
  await expect(page.getByLabel("Source column for Unit price")).toHaveValue("Cost USD");
  await approve(page);
  await expect(page.getByRole("cell", { name: "9007199254740993.25", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Start over" }).click();
  await page.locator("input[type=file]").setInputFiles("../backend/eval/golden/challenge_02.csv");
  await expect(page.getByLabel("Source column for Available stock")).toHaveValue("Quantity");
  await approve(page);
  await expect(page.getByRole("cell", { name: "9007199254740993", exact: true })).toBeVisible();
  await expect(page.getByRole("cell", { name: "9223372036854775807", exact: true })).toBeVisible();
});

test("starting over ignores a delayed suggestion and clears errors", async ({ page }) => {
  await openUpload(page);
  let release!: () => void;
  const gate = new Promise<void>(resolve => { release = resolve; });
  await page.route("**/api/mappings/suggest", async route => {
    await gate;
    await route.fulfill({ status: 502, json: { detail: "Outdated suggestions" } });
  }, { times: 1 });
  const pending = page.waitForRequest("**/api/mappings/suggest");
  await page.locator("input[type=file]").setInputFiles(sample);
  await pending;
  await page.getByRole("button", { name: "Start over" }).click();
  const response = page.waitForResponse("**/api/mappings/suggest");
  release();
  await (await response).finished();
  await expect(page.getByRole("heading", { name: "Start a new data job" })).toBeVisible();
  await expect(page.getByText("Outdated suggestions")).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Review mapping/ })).toBeDisabled();
});

test("competing prices are left unresolved until manual review", async ({ page }) => {
  await openUpload(page);
  await page.locator("input[type=file]").setInputFiles("../backend/eval/golden/challenge_01.csv");
  await expect(page.getByLabel("Source column for Product name")).toHaveValue("Name");
  await expect(page.getByLabel("Source column for SKU")).toHaveValue("Product Code");
  await expect(page.getByText(/Competing header matches/)).toBeVisible();
  await expect(page.getByLabel("Source column for Unit price")).toHaveValue("");
  await page.getByRole("checkbox").check();
  await page.getByLabel("Source column for Unit price").selectOption("List Price");
  await expect(page.getByRole("checkbox")).not.toBeChecked();
  await approve(page);
  await expect(page.getByRole("cell", { name: "60", exact: true })).toBeVisible();
});

test("separate currency evidence is explicitly selected and preserved", async ({ page }) => {
  await openUpload(page);
  await page.locator("input[type=file]").setInputFiles({
    name: "units.csv", mimeType: "text/csv",
    buffer: Buffer.from("Product,Price,Currency\nChair,5,USD\nDesk,5,EUR\n"),
  });
  await page.getByLabel("Currency source for price").selectOption("Currency");
  await approve(page);
  await expect(page.getByText(/mixed currency/i)).toBeVisible();
  for (const unit of ["EUR", "USD"]) {
    await expect(page.getByRole("cell", { name: unit, exact: true })).toBeVisible();
  }
});


test("a failed suggestion permits manual review and preserves rejected currency evidence", async ({ page }) => {
  await openUpload(page);
  await page.route("**/api/mappings/suggest", route =>
    route.fulfill({ status: 502, json: { detail: "Suggestion service unavailable" } }));
  await page.locator("input[type=file]").setInputFiles({
    name: "manual.csv", mimeType: "text/csv",
    buffer: Buffer.from("Product,Unit_Cost,priceCurrency\nChair,bad,USD\n"),
  });
  await expect(page.getByText("Suggestion service unavailable")).toBeVisible();
  await page.getByLabel("Source column for Product name").selectOption("Product");
  await page.getByLabel("Source column for Unit price").selectOption("Unit_Cost");
  await page.getByRole("checkbox").check();
  await page.getByLabel("Currency source for price").selectOption("priceCurrency");
  await expect(page.getByRole("checkbox")).not.toBeChecked();
  await expect(page.getByRole("button", { name: "Approve & clean" })).toBeDisabled();
  await approve(page);
  await expect(page.getByText("2 rejected values preserved")).toBeVisible();
  await expect(page.getByRole("cell", { name: "USD", exact: true })).toBeVisible();
  await page.getByRole("button", { name: /Original data/ }).click();
  await expect(page.getByRole("columnheader", { name: "Unit_Cost" })).toBeVisible();
});

test("keyboard alternatives respect conflicts and invalidate earlier approval", async ({ page }) => {
  await openUpload(page);
  await page.locator("input[type=file]").setInputFiles({
    name: "wholesale-list.csv", mimeType: "text/csv",
    buffer: Buffer.from("Product Name,SKU,Selling Price,Purchase Price,Stock,Date\nLamp,A12,45,30,6,2026-03-14\n"),
  });
  const summary = page.getByText("2 alternatives for Unit price");
  await expect(summary).toBeVisible();
  await summary.focus();
  await page.keyboard.press("Enter");
  const use = page.getByRole("button", { name: "Use Purchase Price for Unit price" });
  await expect(use).toBeVisible();
  if (process.env.CAPTURE_REVIEW) {
    for (const width of [1440, 390]) {
      await page.setViewportSize({ width, height: 960 });
      await page.screenshot({ path: process.env.CAPTURE_REVIEW + "/" + width + ".png",
        fullPage: true, animations: "disabled" });
    }
    await page.setViewportSize({ width: 1440, height: 960 });
  }
  await page.getByLabel("Source column for SKU").selectOption("Purchase Price");
  await expect(use).toBeDisabled();
  await page.getByLabel("Source column for SKU").selectOption("SKU");
  await page.getByRole("checkbox").check();
  await use.press("Enter");
  await expect(page.getByRole("checkbox")).not.toBeChecked();
  await approve(page);
  await expect(page.getByRole("cell", { name: "30", exact: true })).toBeVisible();
  await page.getByRole("button", { name: /Review mapping/ }).click();
  await page.getByText("1 alternative for Unit price").click();
  await page.getByRole("button", { name: "Use Selling Price for Unit price" }).click();
  await expect(page.getByRole("button", { name: /Clean & validate/ })).toBeDisabled();
});

test("incompatible values require manual selection", async ({ page }) => {
  await openUpload(page);
  await page.locator("input[type=file]").setInputFiles({
    name: "missing.csv", mimeType: "text/csv", buffer: Buffer.from("Product,Price\nMug,unknown\n"),
  });
  await page.getByText("1 alternative for Unit price").click();
  await expect(page.getByText(/No sample fits/)).toBeVisible();
  await expect(page.getByLabel("Source column for Unit price")).toHaveValue("");
});
