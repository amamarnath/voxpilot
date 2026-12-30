// Playback epochs are separate from the input stream and booking revision.
export class EpochPlayer {
  constructor({onSample=()=>{},onFlush=()=>{}}={}){this.epoch=-1;this.next=0;this.onSample=onSample;this.onFlush=onFlush;this.active=false;}
  start(epoch){if(epoch<=this.epoch)return false;this.onFlush();this.epoch=epoch;this.next=0;this.active=true;return true;}
  cancel(epoch){if(epoch<this.epoch)return false;this.onFlush();this.epoch=epoch;this.active=false;return true;}
  frame(buffer){
    if(!(buffer instanceof ArrayBuffer)||buffer.byteLength!==972||!this.active)return false;
    const v=new DataView(buffer);
    if(v.getUint8(0)!==86||v.getUint8(1)!==80||v.getUint8(2)!==1||v.getUint8(3)!==2)return false;
    if(v.getUint32(4,true)!==this.epoch||v.getUint32(8,true)!==this.next)return false;
    this.next++;
    const samples=new Float32Array(480);
    for(let i=0;i<480;i++)samples[i]=v.getInt16(12+i*2,true)/32768;
    this.onSample(samples,this.epoch);return true;
  }
}

export function localSpeech(env,text,language,onEnd,onError,onStart=()=>{}){
  const locale=language==="ta"?"ta":"en";
  const voice=env.speechSynthesis?.getVoices().find(v=>v.localService===true&&v.lang.toLowerCase().split(/[-_]/)[0]===locale);
  if(!voice||!env.SpeechSynthesisUtterance){onError("No local voice; read the text.");return;}
  const u=new env.SpeechSynthesisUtterance(text);u.voice=voice;u.lang=voice.lang;
  u.onstart=onStart;u.onend=onEnd;u.onerror=()=>onError("Local playback unavailable.");
  try{env.speechSynthesis.speak(u);}catch{onError("Local playback unavailable.");}
}
