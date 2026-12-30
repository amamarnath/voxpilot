// Downmix and windowed-sinc low pass before resampling to 16kHz.
class VoxInput extends AudioWorkletProcessor {
  constructor() {
    super();
    this.half = 16;
    this.history = Array(this.half).fill(0);
    this.position = this.half;
    this.step = sampleRate / 16000;
    this.cutoff = Math.min(0.45, 0.45 * 16000 / sampleRate);
    this.frame = new Int16Array(320);
    this.used = 0;
  }
  process(inputs) {
    const channels = inputs[0];
    if (!channels || !channels.length) return true;
    for (let i=0;i<channels[0].length;i++) {
      let mono=0;
      for (const ch of channels) mono+=ch[i] || 0;
      this.history.push(mono/channels.length);
    }
    while (this.position+this.half < this.history.length) {
      const centre=Math.floor(this.position);
      let v=0, sum=0;
      for(let n=centre-this.half+1;n<=centre+this.half;n++) {
        const t=n-this.position;
        const w=0.5+0.5*Math.cos(Math.PI*t/this.half);
        const sinc=t===0 ? 2*this.cutoff : Math.sin(2*Math.PI*this.cutoff*t)/(Math.PI*t);
        const h=w*sinc;
        v+=(this.history[n]||0)*h; sum+=h;
      }
      v=Math.max(-1,Math.min(1,v/(sum||1)));
      this.frame[this.used++]=Math.round(v*(v<0?32768:32767));
      if(this.used===320) {
        this.port.postMessage(this.frame.buffer,[this.frame.buffer]);
        this.frame=new Int16Array(320); this.used=0;
      }
      this.position+=this.step;
    }
    const discard=Math.max(0,Math.floor(this.position)-this.half);
    this.history.splice(0,discard); this.position-=discard;
    return true; // No live audio is routed into audible playback.
  }
}
registerProcessor("vox-input",VoxInput);
