import {test,expect,type Page} from "@playwright/test";

const widths=[320,390,768,1024,1440,1920];
async function audit(page:Page,name:string,target?:string){
  for(const width of widths){
    await page.setViewportSize({width,height:960});
    const overflow=await page.evaluate(()=>document.documentElement.scrollWidth-window.innerWidth);
    expect.soft(overflow,name+" "+width).toBeLessThanOrEqual(1);
    if(process.env.GALLERY && (width===1440 || width===390)){
      for(const mode of ["light","dark"]){
        await page.getByLabel("Theme",{exact:true}).selectOption(mode);
        await expect(page.locator("html")).toHaveAttribute("data-theme",mode);
        await page.evaluate(sel=>{
          if(!sel){window.scrollTo(0,0);return}
          const element=document.querySelector(sel);
          if(element)window.scrollTo(0,element.getBoundingClientRect().top+window.scrollY-18);
        },target??"");
        await page.screenshot({path:process.env.GALLERY+"/"+name+"-"+mode+"-"+width+".png",animations:"disabled"});
      }
    }
  }
  await page.setViewportSize({width:1440,height:960});
}

test("theme, keyboard and responsive inventory journey",async({page})=>{
  test.setTimeout(150000);
  await page.emulateMedia({colorScheme:"dark",reducedMotion:"reduce"});
  await page.goto("/");
  await expect(page.locator("html")).toHaveAttribute("data-theme","dark");
  await page.getByLabel("Theme",{exact:true}).selectOption("light");
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme","light");
  await page.getByLabel("Toggle sidebar").press("Enter");
  await expect(page.locator(".sidebar")).toBeHidden();
  await page.getByLabel("Toggle sidebar").press("Enter");
  await audit(page,"welcome");
  await page.getByText("New data job").click();
  await audit(page,"upload");
  const file=page.locator("input[type=file]");
  await file.setInputFiles("../demo/supplier.xlsx");
  await page.getByRole("combobox",{name:"Worksheet"}).selectOption("Inventory");
  await expect(page.getByText("Import worksheet")).toBeEnabled();
  await audit(page,"worksheet");
  await file.setInputFiles("../demo/supplier.json");
  await expect(page.getByLabel("Source column for Unit price")).toHaveValue("Price USD");
  await page.getByRole("button",{name:/Upload & profile/}).click();
  await audit(page,"profile");
  await page.getByRole("button",{name:/Review mapping/}).click();
  await page.getByRole("checkbox").check();
  await page.getByRole("button",{name:"Approve & clean"}).click();
  await expect(page.getByText("1–6 of 9 issues")).toBeVisible();
  await audit(page,"validation","#downloads");
  await audit(page,"repair","#repairs");
  await page.locator(".assistant summary").press("Enter");
  await page.locator(".assistant").getByText("What should I fix first?").click();
  await expect(page.locator(".assistant .rs-impact")).toBeVisible();
  await audit(page,"assistant",".assistant");
  await page.getByRole("button",{name:"Use 40.50"}).click();
  await page.getByText("Preview impact").click();
  await expect(page.getByText(/Projected completeness/)).toBeVisible();
  await audit(page,"comparison","#repairs");
  page.once("dialog",d=>d.accept());
  await page.getByText("Apply corrections").click();
  await expect(page.getByText("Version 2",{exact:true}).first()).toBeVisible();
  await page.getByRole("button",{name:"Overview"}).click();
  await expect(page.getByText("Original → version 2")).toBeVisible();
  await audit(page,"dashboard");
  await page.setViewportSize({width:320,height:640});
  await page.getByLabel("Open menu").press("Enter");
  await page.keyboard.press("Escape");
  await expect(page.getByLabel("Open menu")).toBeFocused();
});

test("schema drift and alternatives remain readable",async({page})=>{
  test.setTimeout(90000);
  await page.goto("/");
  await page.getByText("New data job").click();
  const file=page.locator("input[type=file]");
  await file.setInputFiles("../demo/week-1.csv");
  await page.getByLabel("Currency source for price").selectOption("Currency");
  await page.getByRole("checkbox").check();
  await page.getByRole("button",{name:"Approve & clean"}).click();
  await page.getByLabel("Template name").fill("Oak & Linen");
  await page.getByText("Save as template").click();
  await page.getByText("Start over").click();
  await file.setInputFiles("../demo/week-3.csv");
  await page.getByText("Apply template").click();
  await page.getByText("1 alternative for Unit price").click();
  await audit(page,"drift",".templates");
  await audit(page,"mapping",".mapping-card");
});
