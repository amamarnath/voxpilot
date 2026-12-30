const {chromium}=require("../console/node_modules/playwright");
const assert=require("node:assert/strict"),path=require("node:path");
(async()=>{
const browser=await chromium.launch({channel:"chrome",headless:true,args:["--use-fake-device-for-media-stream","--use-fake-ui-for-media-stream","--use-file-for-fake-audio-capture="+path.resolve("var/voice-input-fixture.wav")+"%noloop","--mute-audio"]});
try{
 const page=await browser.newPage({viewport:{width:1366,height:900}});
 const errors=[];page.on("pageerror",e=>errors.push(e.message));
 await page.goto("http://127.0.0.1:8023/audio-demo");
 await page.locator("#guide-returning").click();
 await page.evaluate(()=>{
   const wave=document.querySelector("#voice-wave");window.waveMax=0;window.waveChanges=0;
   new MutationObserver(()=>{const n=Number(wave.dataset.level||0);window.waveMax=Math.max(window.waveMax,n);if(n>.025)window.waveChanges++;}).observe(wave,{attributes:true,attributeFilter:["data-level"]});
 });
 await page.waitForFunction(()=>document.querySelector("#voice-provider").textContent.includes("local"));
 await page.locator("#speech-language").selectOption("en");
 await page.locator("#connect").click();
 await page.locator("#mic-meter").waitFor({state:"visible",timeout:20000});
 await page.waitForFunction(()=>document.querySelector("#proposal-card").dataset.filled==="true",{},{timeout:60000});
 assert.equal(await page.locator("#confirmed").textContent(),"None");
 assert.notEqual(await page.locator("#candidate").textContent(),"None");
 assert.equal(await page.locator("#replay-play").isDisabled(),false);
 assert.ok((await page.locator("#replay-wave i").count())===32);
 console.log("In-memory replay enabled with 32-bar waveform and badges:",await page.locator("#audio-badges").textContent());
 const wave=await page.evaluate(()=>({max:window.waveMax,changes:window.waveChanges}));
 assert(wave.max>.025&&wave.changes>1);console.log("Actual waveform audio level changed",wave.changes,"times");
 console.log("Synthetic microphone -> real browser worklet -> WebSocket -> local ASR -> proposal: PASS");
 await page.locator("#stop").click();
 await page.locator("#connect").waitFor({state:"visible"});
 assert.equal(await page.locator("#voice-wave").getAttribute("data-level"),"0");
 assert.deepEqual(errors,[]);
 console.log("No physical microphone, external provider or booking confirmation used.");
}finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});

