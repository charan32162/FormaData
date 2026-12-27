import { expect, test, type Page } from "@playwright/test";
import { readFile } from "node:fs/promises";

async function openStudio(page: Page) {
  await page.goto("/");
  await page.getByText("New data job").click();
  await page.locator("input[type=file]").setInputFiles("../demo/repair-studio.csv");
  await expect(page.getByLabel("Source column for Unit price")).toHaveValue("Price USD");
  await page.getByRole("checkbox").check();
  await page.getByRole("button",{name:"Approve & clean"}).click();
  const studio = page.locator(".repair-studio");
  await expect(studio.getByText("1–6 of 9 issues")).toBeVisible();
  return studio;
}

test("drafts, server validation, approval, export and restore", async ({page})=>{
  await page.setViewportSize({width:1440,height:960});
  const s = await openStudio(page);
  const click = (name:string) => s.getByRole("button",{name,exact:true}).click();
  const stock = s.getByLabel("Correction for Stock row 2");
  await stock.fill("-5");
  await click("Preview impact");
  await expect(s.getByText(/1 rejected/)).toBeVisible();
  await expect(s.getByText("Apply corrections")).toBeDisabled();
  await click("Reset Stock row 2");
  await expect(stock).toHaveValue("");
  await click("Undo");
  await expect(stock).toHaveValue("-5");
  await click("Redo");
  await stock.fill("6");
  await click("Discard all");
  await expect(stock).toHaveValue("");
  await click("Use 40.50");
  await stock.fill("6");
  await s.getByLabel("Correction for Product Name row 2").fill("Desk lamp");
  await s.getByLabel("Correction for Record Date row 2").fill("2026-04-03");
  await click("Preview impact");
  await expect(s.getByText(/4 valid · 0 rejected · 1 newly accepted row · 5 remaining/)).toBeVisible();
  await expect(s.getByText(/Projected completeness 70% → 83%/)).toBeVisible();
  if(process.env.REPAIR_SHOTS) await s.screenshot({path:process.env.REPAIR_SHOTS+"/repair-desktop.png",animations:"disabled"});
  await stock.fill("7");
  await expect(s.getByText("Apply corrections")).toBeDisabled();
  await click("Preview impact");
  page.once("dialog",d=>d.dismiss());
  await click("Apply corrections");
  await expect(s.getByText("Version 1",{exact:true}).first()).toBeVisible();
  page.on("dialog",d=>d.accept());
  await click("Apply corrections");
  await expect(s.getByText("Version 2",{exact:true}).first()).toBeVisible();
  await s.getByLabel("Resolution status").selectOption("resolved");
  await expect(s.getByText("1–4 of 4 issues")).toBeVisible();
  for(const link of ["Correction report JSON","Correction report CSV","Download corrected CSV"]){
    const pending = page.waitForEvent("download");
    await s.getByText(link,{exact:true}).click();
    expect(await readFile(await (await pending).path(),"utf8")).toContain("Desk lamp");
  }
  await s.locator("summary").click();
  await click("Restore version 1");
  await expect(s.getByText("Version 3",{exact:true}).first()).toBeVisible();
  await expect(s.getByText("1–6 of 9 issues")).toBeVisible();
  await expect(stock).toHaveValue("");
});

test("mobile search, filter, keyboard and paging keep drafts", async ({page})=>{
  const s = await openStudio(page);
  await page.setViewportSize({width:390,height:844});
  await s.getByText("Next issues").click();
  await s.getByRole("button",{name:"Use 12.50"}).press("Enter");
  await s.getByText("Previous issues").click();
  await s.getByLabel("Issue column").selectOption("Stock");
  await expect(s.getByText("1–2 of 2 issues")).toBeVisible();
  await s.getByRole("button",{name:"Use 10",exact:true}).click();
  await expect(s.getByText("2 drafts / 100")).toBeVisible();
  expect(await s.evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true);
  if(process.env.REPAIR_SHOTS) await s.screenshot({path:process.env.REPAIR_SHOTS+"/repair-mobile.png",animations:"disabled"});
  await s.getByLabel("Search issues").fill("1O");
  await expect(s.getByText("1–1 of 1 issues")).toBeVisible();
  await expect(s.getByLabel("Correction for Stock row 5")).toHaveValue("10");
});

test("applying a saved mapping after repairs clears exports and requires approval", async ({page})=>{
  const s = await openStudio(page);
  await page.getByLabel("Template name").fill("Original supplier");
  await page.getByText("Save as template").click();
  await s.getByRole("button",{name:"Use 40.50"}).click();
  await s.getByText("Preview impact").click();
  page.once("dialog",d=>d.accept());
  await s.getByText("Apply corrections").click();
  await expect(s.getByText("Version 2",{exact:true}).first()).toBeVisible();
  await page.getByText("Apply template").click();
  await expect(s).toHaveCount(0);
  await expect(page.getByRole("checkbox")).not.toBeChecked();
  await expect(page.locator('a[href*="/api/exports/"]')).toHaveCount(0);
  // Mixed sample evidence requires a fresh human choice for both optional fields.
  for (const [label, source] of [["Unit price", "Price USD"], ["Record date", "Record Date"]]) {
    const input = page.getByLabel("Source column for "+label);
    await expect(input).toHaveValue("");
    await input.selectOption(source);
  }
  await page.getByRole("checkbox").check();
  await page.getByRole("button",{name:"Approve & clean"}).click();
  await expect(s.getByText("1–6 of 9 issues")).toBeVisible();
});
