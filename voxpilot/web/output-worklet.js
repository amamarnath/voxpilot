// The main thread rejects old epochs; this second boundary also rejects late PCM.
class VoxOutput extends AudioWorkletProcessor{
  constructor(){
    super();this.epoch=-1;this.queue=[];this.offset=0;this.finished=false;this.started=false;this.buffering=true;
    this.port.onmessage=({data:d})=>{
      if(d.type==="reset"){this.epoch=d.epoch;this.queue=[];this.offset=0;this.finished=false;this.started=false;this.buffering=true;this.port.postMessage({type:"flushed",epoch:this.epoch});}
      else if(d.epoch!==this.epoch)return;
      else if(d.type==="frame"){
        if(this.queue.length>=25){this.queue=[];this.offset=0;this.port.postMessage({type:"overflow",epoch:this.epoch});return;}
        this.queue.push(d.samples);
      }else if(d.type==="end")this.finished=true;
    };
  }
  process(_in,outputs){
    const out=outputs[0][0];
    if(!out)return true;
    // Buffer 120 ms at startup and after an underrun. A short final reply
    // drains immediately when the end marker arrives.
    if(this.buffering&&!this.finished&&this.queue.length<6){out.fill(0);return true;}
    this.buffering=false;
    for(let i=0;i<out.length;i++){
      if(!this.queue.length){out[i]=0;if(!this.finished)this.buffering=true;continue;}
      if(!this.started){this.started=true;this.port.postMessage({type:"first",epoch:this.epoch});}
      out[i]=this.queue[0][this.offset++];
      if(this.offset===this.queue[0].length){this.queue.shift();this.offset=0;}
    }
    if(this.finished&&!this.queue.length){this.finished=false;this.port.postMessage({type:"complete",epoch:this.epoch});}
    return true;
  }
}
registerProcessor("vox-output",VoxOutput);
