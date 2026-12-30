import {test} from "node:test";
import assert from "node:assert/strict";
import {EpochPlayer,localSpeech} from "../voxpilot/web/player.mjs";
function packet(epoch,seq){
  const b=new ArrayBuffer(972),v=new DataView(b);
  [86,80,1,2].forEach((x,i)=>v.setUint8(i,x));v.setUint32(4,epoch,true);v.setUint32(8,seq,true);
  return b;
}
test("three delayed PCM frames cannot play after flush",()=>{
  const played=[];let flushed=0;
  const p=new EpochPlayer({onSample:(_,e)=>played.push(e),onFlush:()=>flushed++});
  assert(p.start(1));assert(p.frame(packet(1,0)));assert(p.cancel(2));
  for(let n=1;n<4;n++)assert.equal(p.frame(packet(1,n)),false);
  assert(p.start(3));assert(p.frame(packet(3,0)));assert.deepEqual(played,[1,3]);assert.equal(flushed,3);
});
test("remote voice is never chosen",()=>{
  let spoken=false;let reason="";
  localSpeech({speechSynthesis:{getVoices:()=>[{localService:false,lang:"ta"}],speak:()=>spoken=true}},"hello","ta",()=>{},s=>reason=s);
  assert.equal(spoken,false);assert.match(reason,/No local voice/);
});
