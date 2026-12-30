import test from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import {readFileSync} from "node:fs";
const source=readFileSync(new URL("../voxpilot/web/output-worklet.js",import.meta.url),"utf8");
test("PCM buffers six frames before playing, handles pause and rejects stale epochs",()=>{
 let Processor;
 const messages=[];
 vm.runInNewContext(source,{AudioWorkletProcessor:class{constructor(){this.port={postMessage:d=>messages.push(d)};}},registerProcessor:(_,p)=>{Processor=p;}});
 const processor=new Processor(),receive=data=>processor.port.onmessage({data});
 receive({type:"reset",epoch:1});
 const frame=new Float32Array(480).fill(.5);
 receive({type:"frame",epoch:1,samples:frame});
 let out=new Float32Array(128);
 processor.process([],[[out]]);assert(out.every(v=>v===0));
 for(let i=0;i<5;i++)receive({type:"frame",epoch:1,samples:frame});
 out=new Float32Array(128);processor.process([],[[out]]);assert(out.every(v=>v===.5));
 receive({type:"reset",epoch:2});
 receive({type:"frame",epoch:1,samples:frame});
 out=new Float32Array(128);processor.process([],[[out]]);assert(out.every(v=>v===0));
 receive({type:"frame",epoch:2,samples:frame});receive({type:"end",epoch:2});
 out=new Float32Array(480);processor.process([],[[out]]);assert(out.every(v=>v===.5));
 assert(messages.some(m=>m.type==="complete"&&m.epoch===2));
});

