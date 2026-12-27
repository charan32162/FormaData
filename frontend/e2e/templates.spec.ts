import { test, expect, type Page } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { compare, library, parseTemplate, snapshot, storageKey } from "../src/templates";
import type { DatasetProfile, Mapping } from "../src/types";

const profile: DatasetProfile = {
  upload_id: "private", filename: "private.csv", row_count: 1, column_count: 2, duplicate_rows: 0,
  skipped_blank_records: 0, remote_available: false, preview: [{ Product: "secret" }],
  columns: ["Product", "Price"].map((name,i) => ({
    name, inferred_type: i ? "number" : "text", sample_values: ["secret"], missing_count: 0,
  })),
};
const mappings: Mapping[] = ["name", "price"].map((target_field,i) => ({
  target_field, source_column: profile.columns[i].name, status: "suggested", confidence: .8, explanation: "secret",
}));
const make = () => snapshot(profile, mappings, "Supplier");

test("template snapshot contains no upload, samples or explanations", () => {
  const raw = JSON.stringify(make());
  expect(raw).not.toMatch(/secret|private|sample_values|upload_id|preview|confidence/);
  expect(parseTemplate(raw)).toEqual(JSON.parse(raw));
});

test("strict import rejects malformed, oversized, unsupported and duplicate data", () => {
  const t = make();
  for (const data of ["{", " ".repeat(65537), ...[
    { ...t, format: 2 }, { ...t, version: 2 }, { ...t, rows: [] },
    { ...t, mappings: [t.mappings[0], t.mappings[0]] },
    { ...t, mappings: [t.mappings[0], { target: "stock", source: "Product" }] },
    { ...t, mappings: [{ target: "exec", source: "Price" }] },
    { ...t, mappings: [t.mappings[1]] },
  ].map(x => JSON.stringify(x))]) expect(() => parseTemplate(data)).toThrow();
  expect(() => library(JSON.stringify([t,t]))).toThrow();
});

test("duplicate or missing required headers are never reused", () => {
  for (const p of [{ ...profile, duplicate_headers: ["Product"] }, { ...profile, columns: profile.columns.slice(1) }])
    expect(compare(make(), p, mappings).mappings[0].source_column).toBeNull();
});

test("missing companion clears the price and warns", () => {
  const t = make();
  t.columns.push({ header: "Currency", type: "text" });
  t.mappings[1].currency = "Currency";
  const report = compare(t, profile, mappings);
  expect(report.mappings[1].source_column).toBeNull();
  expect(JSON.stringify(report.rows)).toContain("Currency companion");
});

async function upload(page: Page, week: number) {
  await page.locator('input[type=file]').setInputFiles("../demo/week-" + week + ".csv");
  await expect(page.getByLabel("Source column for Product name")).toHaveValue("Product Name");
}
async function processWeek(page: Page) {
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Approve & clean" }).click();
  await expect(page.getByText("Cleaning complete")).toBeVisible();
}
async function save(page: Page) {
  await page.goto("/");
  await page.getByText("New data job").click();
  await upload(page, 1);
  await page.getByLabel("Currency source for price").selectOption("Currency");
  await processWeek(page);
  await page.getByLabel("Template name").fill("Oak & Linen");
  await page.getByText("Save as template").click();
  await expect(page.getByLabel("Saved template")).toBeVisible();
}

test("three supplier weeks, reload, review, drift and explicit update", async ({ page }) => {
  test.setTimeout(60000);
  await save(page);
  await page.reload();
  await page.getByText("New data job").click();
  await upload(page, 2);
  await page.getByRole("checkbox").check();
  await page.getByText("Apply template").click();
  await expect(page.locator(".drift")).toContainText("Compatible");
  await expect(page.locator(".drift")).toContainText("Reordered");
  await expect(page.getByRole("checkbox")).not.toBeChecked();
  await expect(page.getByLabel("Currency source for price")).toHaveValue("Currency");
  await processWeek(page);
  await page.getByText("Apply template").click();
  await expect(page.getByRole("button", { name: /Clean & validate/ })).toBeDisabled();
  await page.getByText("Start over").click();
  await upload(page, 3);
  await page.getByText("Apply template").click();
  for (const label of ["Needs review", "Stock", "Discount", "Record Date (date → text)", "Unit Price → Selling Price"])
    await expect(page.locator(".drift")).toContainText(label);
  await expect(page.getByLabel("Source column for Unit price")).toHaveValue("");
  await page.getByText("1 alternative for Unit price").click();
  if (process.env.TEMPLATE_SHOTS) {
    for (const width of [1440,390]) {
      await page.setViewportSize({width,height:950});
      await page.screenshot({path: process.env.TEMPLATE_SHOTS + "/templates-" + width + ".png",
        fullPage:true, animations:"disabled"});
    }
    await page.setViewportSize({width:1440,height:950});
  }
  await page.getByRole("button", {name:"Use Selling Price for Unit price"}).click();
  await page.getByLabel("Currency source for price").selectOption("Currency");
  await page.getByLabel("Source column for Record date").selectOption("Record Date");
  await processWeek(page);
  const stored = () => page.evaluate(key => localStorage.getItem(key), storageKey);
  expect(await stored()).toContain("Unit Price");
  page.once("dialog", d => d.accept());
  await page.getByText("Update template").click();
  await expect.poll(stored).toContain("Selling Price");
});

test("export, rename, cancel deletion, delete and reimport", async ({page}) => {
  await save(page);
  await page.getByText("Manage templates").click();
  const download = page.waitForEvent("download");
  await page.getByText("Export JSON").click();
  const buffer = await readFile(await (await download).path());
  expect(buffer.toString()).not.toMatch(/Oak tray|OT-011|24\.50|sample_values/);
  page.once("dialog", d => d.accept("New title"));
  await page.getByText("Rename", {exact:true}).click();
  await expect(page.getByLabel("Saved template")).toContainText("New title");
  for (const accept of [false,true]) {
    page.once("dialog", d => accept ? d.accept() : d.dismiss());
    await page.getByText("Delete", {exact:true}).click();
    await expect(page.getByLabel("Saved template")).toHaveCount(accept ? 0 : 1);
  }
  const input = page.getByLabel("Import JSON");
  await input.setInputFiles({name:"bad.json",mimeType:"application/json",buffer:Buffer.from("{}")});
  await expect(page.getByText(/Unsupported schema/)).toBeVisible();
  await input.setInputFiles({name:"saved.json",mimeType:"application/json",buffer});
  await expect(page.getByLabel("Saved template")).toContainText("Oak & Linen");
});

test("corrupt storage can be cleared without processing", async ({page}) => {
  await page.goto("/");
  await page.evaluate(key => localStorage.setItem(key,"{"),storageKey);
  await page.getByText("New data job").click();
  await upload(page,1);
  page.once("dialog",d=>d.accept());
  await page.getByText("Clear local templates").click();
  await expect(page.getByText(/No templates yet/)).toBeVisible();
});

test("current mixed currencies warn without storing sample evidence", () => {
  const next = structuredClone(profile);
  next.columns[1].sample_values = ["EUR 3", "USD 3"];
  expect(JSON.stringify(compare(make(), next, mappings).rows)).toContain("conflicting currency");
});
