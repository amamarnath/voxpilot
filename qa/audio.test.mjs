import {test} from "node:test";
import assert from "node:assert/strict";
import {encodeFrame,makeCapture} from "../voxpilot/web/capture.mjs";
test("PCM header and samples little endian",()=>{
  const pcm=new Int16Array(320);pcm[0]=-32768;pcm[319]=32767;
  const out=encodeFrame(3,9,pcm.buffer);const v=new DataView(out);
  assert.equal(out.byteLength,652);assert.equal(v.getUint8(0),86);assert.equal(v.getUint32(4,true),3);
  assert.equal(v.getUint32(8,true),9);assert.equal(v.getInt16(12,true),-32768);
  assert.equal(v.getInt16(650,true),32767);assert.throws(()=>encodeFrame(0,0,new ArrayBuffer(2)));
});
test("denied microphone leaves capture stopped",async()=>{
  const statuses=[];const capture=makeCapture({mediaDevices:{getUserMedia:async()=>{throw Error("denied");}},
    AudioContextClass:class{},onStatus:s=>statuses.push(s)});
  await capture.start({readyState:1},1);await capture.stop();
  assert.match(statuses.at(-1),/unavailable/);
});
test("late permission after stop releases tracks",async()=>{
  let resolve;let released=0;
  const capture=makeCapture({mediaDevices:{getUserMedia:()=>new Promise(r=>{resolve=r;})},
    AudioContextClass:class{},onStatus:()=>{}});
  const waiting=capture.start({readyState:1},1);await Promise.resolve();
  await capture.stop();resolve({getTracks:()=>[{stop:()=>released++}]});await waiting;
  assert.equal(released,1);
});
