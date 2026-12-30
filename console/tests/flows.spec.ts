import {test,expect,request} from "@playwright/test";

const base="http://127.0.0.1:8012";
test.beforeAll(async()=>{
 const client=await request.newContext({baseURL:base,extraHTTPHeaders:{Origin:base}});
 expect((await client.post("/v1/demo/login",{data:{alias:"customer-a",access_code:"demo-a-2468"}})).ok()).toBeTruthy();
 const call=await (await client.post("/v1/calls",{data:{}})).json();
 const path=`/v1/calls/${call.call_id}/turns`;
 expect((await client.post(path,{data:{event_id:"m7-propose",version:0,text:"Friday 10 AM"}})).ok()).toBeTruthy();
 expect((await client.post(path,{data:{event_id:"m7-correct",version:1,text:"Wait, Saturday morning ku change pannunga."}})).ok()).toBeTruthy();
 expect((await client.post(path,{data:{event_id:"m7-confirm",version:2,text:"சரி"}})).ok()).toBeTruthy();
 expect((await client.post(`/v1/calls/${call.call_id}/handoff`,{data:{event_id:"m7-review",version:3,reason:"explicit"}})).ok()).toBeTruthy();
 await client.dispose();
});
async function login(page:any){
 await page.goto("/");
 await page.getByLabel("Demo access code").fill("demo-ops-1357");
 await page.getByRole("button",{name:"Enter operator console"}).click();
 await expect(page.getByRole("heading",{name:"Operations overview"})).toBeVisible();
}
test("desktop authoritative booking, timeline, claim, release and measured quality",async({page})=>{
 await page.setViewportSize({width:1366,height:850});await login(page);
 await page.getByRole("button",{name:/customer-a/}).click();
 await expect(page.getByTestId("call-detail")).toContainText("Sat · 9 Jan · 10 AM");
 await expect(page.getByTestId("call-detail")).toContainText("BOOKED");
 await page.getByRole("button",{name:"Claim",exact:true}).click();
 await expect(page.getByRole("button",{name:"Release",exact:true})).toBeVisible();
 await page.getByRole("button",{name:"Release",exact:true}).click();
 await expect(page.getByRole("button",{name:"Claim",exact:true})).toBeVisible();
 await page.getByRole("button",{name:/Quality metrics/}).click();
 await expect(page.getByText("165/180",{exact:true})).toBeVisible();
 await expect(page.getByText("Unseen phrase stress:")).toContainText("0/15");
 await expect(page.getByText(/acoustic interruption/i).first()).toBeVisible();
});
test("mobile layout and keyboard-accessible review",async({page})=>{
 await page.setViewportSize({width:390,height:844});await login(page);
 await page.getByRole("button",{name:/customer-a/}).focus();await page.keyboard.press("Enter");
 await expect(page.getByTestId("call-detail")).toContainText("Sat · 9 Jan · 10 AM");
 const fits=await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth);
 expect(fits).toBeTruthy();
});
