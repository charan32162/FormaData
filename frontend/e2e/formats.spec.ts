import {test,expect} from "@playwright/test";
test("JSON template reuse, explicit Excel selection and downloads",async({page})=>{
  test.setTimeout(60000);
  await page.goto("/");
  await page.getByText("New data job").click();
  const upload=page.locator('input[type=file]');
  const approve=async()=>{
    await page.getByRole("checkbox").check();
    await page.getByRole("button",{name:"Approve & clean"}).click();
    await expect(page.getByText("Cleaning complete")).toBeVisible();
  };
  await upload.setInputFiles("../demo/supplier.json");
  await approve();
  await page.getByLabel("Template name").fill("Cross format");
  await page.getByText("Save as template").click();
  await page.getByText("Start over").click();
  await upload.setInputFiles("../demo/supplier.xlsx");
  await expect(page.getByText("Import worksheet")).toBeDisabled();
  await page.getByRole("combobox",{name:"Worksheet"}).selectOption("Inventory");
  await page.getByText("Import worksheet").click();
  await page.getByText("Apply template").click();
  await expect(page.getByRole("checkbox")).not.toBeChecked();
  await approve();
  for(const format of ["XLSX","JSON"]){
    await page.getByLabel("Export format").selectOption(format);
    const download=page.waitForEvent("download");
    await page.getByText("Download cleaned "+format).click();
    expect((await download).suggestedFilename()).toContain(format.toLowerCase());
  }
});
