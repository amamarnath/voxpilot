export function encodeFrame(epoch,seq,pcm){
  if(!(pcm instanceof ArrayBuffer)||pcm.byteLength!==640) throw new Error("Bad PCM size");
  const out=new ArrayBuffer(652);
  const view=new DataView(out);
  view.setUint8(0,86);view.setUint8(1,80);view.setUint8(2,1);view.setUint8(3,1);
  view.setUint32(4,epoch,true);view.setUint32(8,seq,true);
  const samples=new Int16Array(pcm);
  for(let i=0;i<320;i++)view.setInt16(12+i*2,samples[i],true);
  return out;
}

export function makeCapture({mediaDevices,AudioContextClass,onStatus,onLevel=()=>{},onFrame=()=>{}}){
  let generation=0, current=null, monitorEnabled=false;
  function setMonitor(enabled){
    monitorEnabled=Boolean(enabled);
    if(current?.monitorGain&&current?.ctx){
      current.monitorGain.gain.setValueAtTime(monitorEnabled?0.85:0,current.ctx.currentTime||0);
    }
  }
  async function stop(){
    generation++;
    const x=current; current=null;
    if(!x)return;
    if(x.node){x.node.port.onmessage=null;x.node.disconnect();}
    if(x.monitorGain){x.monitorGain.disconnect();}
    if(x.source)x.source.disconnect();
    if(x.stream)x.stream.getTracks().forEach(t=>t.stop());
    if(x.ctx&&x.ctx.state!=="closed")await x.ctx.close();
  }
  async function start(socket,epoch){
    await stop();
    const token=++generation;
    const x={seq:0};current=x;
    try{
      onStatus("Requesting microphone permission");
      const stream=await mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true},video:false});
      if(generation!==token){stream.getTracks().forEach(t=>t.stop());return;}
      x.stream=stream;
      const ctx=new AudioContextClass();x.ctx=ctx;
      await ctx.audioWorklet.addModule("/audio-demo/input-worklet.js");
      if(generation!==token){if(ctx.state!=="closed")await ctx.close();return;}
      x.source=ctx.createMediaStreamSource(stream);
      x.node=new AudioWorkletNode(ctx,"vox-input");
      const mute=ctx.createGain();mute.gain.value=0;
      x.source.connect(x.node); x.node.connect(mute);mute.connect(ctx.destination);
      // Optional headphone-safe live microphone monitor (strictly off by default).
      if(typeof ctx.createGain==="function"){
        const monitor=ctx.createGain();
        monitor.gain.value=monitorEnabled?0.85:0;
        x.source.connect(monitor);
        monitor.connect(ctx.destination);
        x.monitorGain=monitor;
      }
      x.node.port.onmessage=({data})=>{
        if(generation!==token || socket.readyState!==1)return;
        if(socket.bufferedAmount>25*652){
          onStatus("Network overload; stopped. Restart and repeat.");
          socket.send(JSON.stringify({type:"input.reset"}));void stop();return;
        }
        onFrame(data);
        if(x.seq%5===0){
          const values=new Int16Array(data);let energy=0;
          for(const value of values)energy+=value*value;
          onLevel(Math.min(1,Math.sqrt(energy/values.length)/32768*8));
        }
        socket.send(encodeFrame(epoch,x.seq++,data));
      };
      await ctx.resume();
      if(generation===token)onStatus("Listening locally - transport only");
    }catch(err){
      if(generation===token){await stop();onStatus("Microphone unavailable. Text simulator still works.");}
    }
  }
  return {start,stop,setMonitor};
}
