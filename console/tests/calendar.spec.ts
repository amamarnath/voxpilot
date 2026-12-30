
import {test,expect} from "@playwright/test";
test.skip(process.env.VOXPILOT_TEST_SERVICE!=="1","Start isolated service-calendar fixture first.");
test("rolling calendar, service duration, booking and cancellation in customer UI",async({page})=>{
 await page.goto("http://127.0.0.1:8012/audio-demo");
 await page.getByLabel("Demo code").fill("demo-a-2468");
 await page.getByRole("button",{name:"Sign in"}).click();
 await expect(page.locator("#identity")).toContainText("Signed in");
 await page.getByRole("button",{name:"Connect local demo"}).click();
 await expect(page.locator("#calendar-panel")).toBeVisible();
 await page.locator("#service-kind").selectOption("diagnostic");
 let d=new Date(Date.now()+86400000);
 if(d.getDay()===0)d=new Date(d.getTime()+86400000);
 const day=new Intl.DateTimeFormat("en-CA",{timeZone:"Asia/Kolkata",year:"numeric",month:"2-digit",day:"2-digit"}).format(d);
 await page.locator("#service-date").fill(day);
 await page.getByRole("button",{name:"Find available slots"}).click();
 await expect(page.locator("#slot-status")).toContainText("available times");
 await page.locator("#slot-list button").first().click();
 await expect(page.locator("#draft")).toHaveValue(/~diagnostic$/);
 await page.getByRole("button",{name:"Send reviewed text"}).click();
 await expect(page.locator("#proposed")).toHaveText(/~diagnostic$/);
 await expect(page.locator("#confirmed")).toHaveText("None");
 await page.getByRole("button",{name:"Confirm current proposal"}).click();
 await expect(page.locator("#confirmed")).toHaveText(/~diagnostic$/);
 await page.getByRole("button",{name:"Request cancellation"}).click();
 await expect(page.locator("#proposed")).toHaveText("cancel");
 await page.getByRole("button",{name:"Confirm current proposal"}).click();
 await expect(page.locator("#confirmed")).toHaveText("None");
 await page.getByRole("button",{name:"Disconnect"}).click();
});

