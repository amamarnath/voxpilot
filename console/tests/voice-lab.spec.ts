import {test,expect} from "@playwright/test";
test("fictional customer can sign in to voice lab and book by reviewed text without microphone", async({page})=>{
 await page.goto("http://127.0.0.1:8012/audio-demo");
 await page.getByLabel("Fictional account").selectOption("customer-b");
 await page.getByLabel("Demo code").fill("demo-b-8642");
 await page.getByRole("button",{name:"Sign in"}).click();
 await expect(page.locator("#identity")).toContainText("Signed in");
 await page.getByRole("button",{name:"Connect local demo"}).click();
 await expect(page.locator("#status")).toContainText("microphone off");
 await page.getByLabel("Review or type a phrase").fill("Friday 3 PM");
 await page.getByRole("button",{name:"Send reviewed text"}).click();
 await expect(page.locator("#proposed")).toHaveText("fri15");
 await page.getByLabel("Review or type a phrase").fill("yes");
 await page.getByRole("button",{name:"Send reviewed text"}).click();
 await expect(page.locator("#confirmed")).toHaveText("fri15");
 await page.getByRole("button",{name:"Disconnect"}).click();
 await expect(page.locator("#status")).toContainText("Microphone off");
});

