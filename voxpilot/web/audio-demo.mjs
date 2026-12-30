import {makeCapture} from "./capture.mjs?v=9";
import {EpochPlayer,localSpeech} from "./player.mjs?v=9";
import {UtteranceRecorder} from "./replay.mjs?v=9";
const $=id=>document.querySelector("#"+id),connect=$("connect"),start=$("start"),stop=$("stop");
const status=$("status"),count=$("count"),draft=$("draft"),read=$("read"),send=$("send"),cancel=$("cancel");
let pendingTurn=null, speechMode='off', authMode='demo', connected=false, micActive=false, externalAudio=false, signedIn=false, modeKnown=false, requiresAccount=true, configuredExternal=false, configuredSpeech='off', configuredVoice='local_browser', autoStart=false, consentAccepted=false, resetting=false;
if(location.port==='5179')$('operator-link').href='/';
const modeReady=fetch('/v1/site-mode').then(r=>{if(!r.ok)throw Error();return r.json();}).then(m=>{authMode=m.auth_mode||'demo';modeKnown=true;requiresAccount=m.requires_account!==false;
configuredSpeech=m.speech_mode||"off";configuredVoice=m.voice_mode||"local_browser";configuredExternal=Boolean(m.external_audio);
$("voice-provider").textContent=configuredSpeech==="sarvam"?"Voice & speech: Sarvam AI":configuredSpeech==="off"?"Speech recognition is off — use text or restart with speech enabled.":"Speech: "+configuredSpeech+" · voice: "+configuredVoice;
$("cloud-consent").hidden=!configuredExternal;
if(configuredExternal)$("provider-consent").textContent="I agree to send fictional speech and reply text to the configured provider ("+(configuredSpeech==="sarvam"||configuredVoice==="sarvam"?"Sarvam AI":"Groq")+").";$('account-panel').hidden=!requiresAccount;$('demo-alias').hidden=authMode==='managed';$('managed-account').hidden=authMode!=='managed';if(authMode==='managed'){$('demo-hint').hidden=true;$('credential-label').textContent='Password';$('identity').textContent='Use your provisioned account.';$('call-hint').textContent='Sign in with your account, then start a call.';}else{$('call-hint').textContent='Start a voice call with the selected fictional customer.';}}).catch(()=>{});
let socket=null,generation=0,acks=0,inputEpoch=0,call=null,ctx=null,node=null,reading=null;
const recorder=new UtteranceRecorder({maxFrames:700,preRollFrames:12,maxClips:5,sampleRate:16000});
const clipUrls=new Map();
let replayAudio=null, playingClipId=null, replayRaf=0, micFrames=0, micClipBuf=[];
const MIC_CLIP_MAX=700; // 14s rolling fallback if VAD never triggers
function sealFallbackClip(){
  if(!recorder.enabled||micClipBuf.length<5)return false;
  recorder.markStart();
  const frames=micClipBuf.splice(0);
  // Seed recorder with captured mic frames directly when server VAD did not fire.
  recorder.active=frames.slice(-MIC_CLIP_MAX);
  const done=recorder.markEnd();
  if(done){done.evicted.forEach(revokeClip);renderReplay();return true;}
  return false;
}
function revokeClip(clip){
  if(!clip)return;
  const u=clipUrls.get(clip.id);
  if(u){URL.revokeObjectURL(u);clipUrls.delete(clip.id);}
}
function stopReplay(){
  if(replayRaf){cancelAnimationFrame(replayRaf);replayRaf=0;}
  if(replayAudio){replayAudio.pause();replayAudio.currentTime=0;replayAudio=null;}
  playingClipId=null;
  const btn=$("replay-play");
  if(btn){btn.dataset.playing="false";btn.textContent="▶ Play my speech";}
  [...$("replay-wave").children].forEach(i=>i.classList.remove("played"));
}
function clearReplays(){
  stopReplay();
  micClipBuf=[];
  recorder.clear().forEach(revokeClip);
  $("replay-play").disabled=true;
  $("replay-clear").disabled=true;
  $("replay-save").hidden=true;$("replay-save").disabled=true;
  $("replay-note").textContent="Speak a turn to hear it back here (in-memory only — never saved to disk).";
  $("clip-history-details").hidden=true;
  $("clip-list").replaceChildren();
  $("audio-badges").replaceChildren();
  $("replay-wave").replaceChildren();
}
function fmtWarning(w){
  return {too_quiet:"Low volume",clipped:"Clipped audio",high_noise:"Background noise",very_short:"Very short"}[w]||w;
}
function renderReplay(){
  const clip=recorder.latest;
  if(!clip){
    $("replay-play").disabled=true;
    $("replay-clear").disabled=true;
    $("clip-history-details").hidden=true;
    return;
  }
  $("replay-play").disabled=false;
  $("replay-clear").disabled=false;
  $("replay-note").textContent="Ready — click Play my speech to hear the exact audio sent for recognition (RAM only).";
  $("replay-wave").replaceChildren(...clip.peaks.map(p=>{
    const i=document.createElement("i");
    i.style.height=(4+Math.round(p*22))+"px";
    return i;
  }));
  const badges=[];
  badges.push([(clip.durationMs/1000).toFixed(1)+"s",""]);
  badges.push([clip.rmsDbfs.toFixed(0)+" dBFS",""]);
  if(clip.quality?.snr_db!==undefined)badges.push(["SNR "+clip.quality.snr_db.toFixed(0)+" dB",clip.quality.snr_db>=12?"good":"warn"]);
  if(clip.language)badges.push([clip.language.toUpperCase(),""]);
  if(clip.confidence!==null)badges.push([Math.round(clip.confidence*100)+"% conf",clip.uncertain?"warn":"good"]);
  if(clip.elapsedMs!==null)badges.push([Math.round(clip.elapsedMs)+" ms ASR",""]);
  for(const w of (clip.quality?.warnings||[]))badges.push([fmtWarning(w),"warn"]);
  $("audio-badges").replaceChildren(...badges.map(([label,cls])=>{
    const s=document.createElement("span");
    s.className="audio-badge"+(cls?" "+cls:"");
    s.textContent=label;
    return s;
  }));
  $("clip-history-details").hidden=recorder.clips.length<2;
  $("clip-history-summary").textContent=`Recent voice turns (${recorder.clips.length} in RAM)`;
  $("clip-list").replaceChildren(...recorder.clips.map((item,idx)=>{
    const row=document.createElement("div");row.className="clip-item";
    const label=document.createElement("span");
    const dur=(item.durationMs/1000).toFixed(1)+"s";
    label.textContent=`#${recorder.clips.length-idx} (${dur}) · ${item.text||"(processing…)"}`;
    label.title=item.text||"Captured utterance";
    const b=document.createElement("button");b.type="button";
    b.textContent=playingClipId===item.id?"Stop":"▶ Play";
    b.addEventListener("click",()=>playClip(item));
    row.append(label,b);return row;
  }));
}
function playClip(clip){
  if(!clip)return;
  if(playingClipId===clip.id){stopReplay();return;}
  stopReplay();
  // Avoid talking over the assistant voice.
  if(player.active){flush(player.epoch);control("reply.cancel");}
  let url=clipUrls.get(clip.id);
  if(!url){url=URL.createObjectURL(new Blob([clip.wavBuffer],{type:"audio/wav"}));clipUrls.set(clip.id,url);}
  const audio=new Audio(url);
  replayAudio=audio;playingClipId=clip.id;
  const btn=$("replay-play");
  btn.dataset.playing="true";btn.textContent="■ Stop playback";
  const waveBars=[...$("replay-wave").children];
  const tick=()=>{
    if(playingClipId!==clip.id||!replayAudio)return;
    const ratio=replayAudio.duration>0?Math.min(1,replayAudio.currentTime/replayAudio.duration):0;
    if(clip===recorder.latest){
      const upto=Math.floor(ratio*waveBars.length);
      waveBars.forEach((b,idx)=>b.classList.toggle("played",idx<=upto));
    }
    replayRaf=requestAnimationFrame(tick);
  };
  audio.onended=()=>{stopReplay();renderReplay();};
  audio.onerror=()=>{stopReplay();setStatus("Could not play captured audio.");};
  renderReplay();
  void audio.play().then(()=>{replayRaf=requestAnimationFrame(tick);}).catch(()=>{stopReplay();setStatus("Playback blocked by browser — try clicking again.");});
}
$("replay-play").addEventListener("click",()=>playClip(recorder.latest));
$("replay-save").addEventListener("click",()=>{
  if(recorder.capturing){const done=recorder.markEnd();if(done){done.evicted.forEach(revokeClip);renderReplay();}}
  else sealFallbackClip();
});
$("replay-clear").addEventListener("click",clearReplays);
$("enable-replay").addEventListener("change",()=>{
  recorder.setEnabled($("enable-replay").checked);
  if(!$("enable-replay").checked)clearReplays();
});
$("mic-monitor").addEventListener("change",()=>capture.setMonitor($("mic-monitor").checked));
// Render only measured audio energy; no synthetic idle movement.
const bars=[...$("voice-wave").children], stage=$("signal-stage"), signalLabel=$("signal-label");
let wavePhase=0;
function paintWave(level, source){
  const amplitude=Number.isFinite(level)?Math.max(0,Math.min(1,level)):0;
  wavePhase+=.65;
  $("voice-wave").dataset.active=String(amplitude>.025&&source==="input");
  $("voice-wave").dataset.level=String(amplitude);
  stage.dataset.live=String(source==="input");
  signalLabel.textContent=source==="input"?"Your microphone · live":source==="output"?"Assistant voice · live":"Microphone off";
  bars.forEach((bar,index)=>{
    const envelope=.33+.67*Math.sin(Math.PI*(index+.5)/bars.length);
    const variation=.65+.35*Math.sin(index*1.28+wavePhase);
    bar.style.height=(7+amplitude*48*envelope*variation).toFixed(1)+"px";
  });
}
function signalLevel(samples){
  if(!samples.length)return 0;
  let sum=0;
  for(const n of samples)sum+=n*n;
  return Math.min(1,Math.sqrt(sum/samples.length)*4);
}
const setStatus=s=>{
  if(s==="Listening locally - transport only"){micActive=true;$("mic-label").textContent="Mic on";s=speechMode==="off"?"Microphone active (speech recognition off)":"Listening - speak naturally";}
  if(s.startsWith("Microphone unavailable")||s.startsWith("Network overload")){
    micActive=false;$("mic-label").textContent="Start speaking";$("mic-level").value=0;
    if(s.startsWith("Network overload")){resetting=true;start.disabled=true;}
    else start.disabled=externalAudio&&!consentAccepted;
  }
  status.textContent=s;
  $("call-card").dataset.state=s==="Speaking"?"speaking":s.startsWith("Listening")?"listening":"idle";
  if(s==="Speaking")paintWave(0,"output");else if(!micActive)paintWave(0,"off");else paintWave(0,"input");
  $("call-hint").textContent=s==="Speaking"?"You can interrupt if you need to change something.":s.startsWith("Listening")?"Tell me what you need, then pause.":s==="Reply complete"?"Speak again or type your next message.":s==="Connected; microphone off"?(externalAudio?"Allow speech processing, then press Start speaking.":"Press Start speaking, or type a message."):"You can also type a message in the conversation panel.";
};
const capture=makeCapture({mediaDevices:navigator.mediaDevices,AudioContextClass:window.AudioContext,onStatus:setStatus,
onFrame:buf=>{
  recorder.pushFrame(buf);
  if(recorder.enabled){
    micClipBuf.push(buf.slice(0));
    if(micClipBuf.length>MIC_CLIP_MAX)micClipBuf.shift();
  }
  micFrames++;
  if(micFrames===5){$("replay-save").hidden=false;$("replay-save").disabled=false;}
  if(micFrames%25===0&&!recorder.capturing&&!recorder.latest){
    $("replay-note").textContent=`Mic active (${(micClipBuf.length*0.02).toFixed(1)}s buffered) — speak louder or click Save clip to hear it.`;
  }
},
onLevel:level=>{if($("call-card").dataset.state!=="speaking")paintWave(level,"input");$("mic-level").value=level;$("mic-meter").hidden=false;$("mic-feedback").textContent=level>.025?"Microphone is receiving sound.":"Microphone connected — speak near it (or raise mic volume).";}});
const player=new EpochPlayer({onFlush:()=>{window.speechSynthesis?.cancel();},
 onSample:(samples,epoch)=>{paintWave(signalLevel(samples),"output");node?.port.postMessage({type:"frame",samples,epoch},[samples.buffer]);}});
function control(type,fields={}){if(socket?.readyState===1)socket.send(JSON.stringify({type,...fields}));}
function flush(epoch){
  player.cancel(epoch);reading=null;
  if(node)node.port.postMessage({type:"reset",epoch});
}
function friendlySlot(value){
  if(!value)return "None";
  const m=/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})~([a-z_-]+)$/.exec(value);
  if(!m)return value;
  const when=new Date(Date.UTC(+m[1],+m[2]-1,+m[3],+m[4],+m[5]));
  const label=new Intl.DateTimeFormat("en-IN",{timeZone:"UTC",weekday:"short",day:"numeric",month:"short",hour:"numeric",minute:"2-digit",hour12:true}).format(when);
  return label+" IST · "+m[6].replaceAll("_"," ").replace(/^./,c=>c.toUpperCase())+" service";
}
function show(state){
  if(call&&state.version<call.version)return;
  call=state;$("reply").textContent=state.reply;$("proposed").textContent=friendlySlot(state.pending);
  $("confirmed").textContent=friendlySlot(state.booking);$("proposal-card").dataset.filled=String(Boolean(state.pending));$("confirmed-card").dataset.filled=String(Boolean(state.booking));$("confirm-booking").disabled=!state.pending;$("request-cancel").disabled=!state.booking;
}
function complete(epoch){
  if(!reading||reading.epoch!==epoch||!player.active)return;
  const version=reading.version;
  reading=null;player.active=false;
  control("reply.ack",{epoch,version});setStatus("Reply complete");
}
async function output(msg){
  if(!player.start(msg.playback_epoch))return;
  reading={epoch:msg.playback_epoch,version:msg.version};
  const current=generation;
  setStatus("Speaking");$("voice-provider").textContent="Playing voice: "+(msg.provider==="sarvam"?"Sarvam AI":msg.provider==="espeak"?"Local eSpeak":msg.provider==="browser"?"Local browser":msg.mode);
  if(msg.mode==="browser"){
    localSpeech(window,msg.text,msg.language,()=>{if(current===generation)complete(msg.playback_epoch);},
      reason=>{flush(msg.playback_epoch);setStatus(reason);},()=>{if(reading?.epoch===msg.playback_epoch)control("reply.first",{epoch:msg.playback_epoch,version:msg.version});});
  }else if(msg.mode==="pcm"&&node)node.port.postMessage({type:"reset",epoch:msg.playback_epoch});
  else{flush(msg.playback_epoch);setStatus("PCM playback unavailable. Read the text.");}
}
async function prepareOutput(){
  if(ctx&&ctx.state!=="closed")return;
  ctx=new AudioContext({sampleRate:24000});
  if(ctx.sampleRate!==24000){await ctx.close();ctx=null;return;}
  await ctx.audioWorklet.addModule("/audio-demo/output-worklet.js");
  node=new AudioWorkletNode(ctx,"vox-output");
  node.port.onmessage=({data:d})=>{
    if(d.type==="first"&&reading?.epoch===d.epoch)control("reply.first",{epoch:d.epoch,version:reading.version});
    if(d.type==="flushed")control("reply.flushed",{epoch:d.epoch});
    if(d.type==="complete")complete(d.epoch);
    if(d.type==="overflow"){flush(d.epoch);control("reply.cancel");setStatus("Playback overload - read text.");}
  };
  node.connect(ctx.destination);await ctx.resume();
}
async function end(){
  generation++;await capture.stop();
  // Preserve the latest captured speech clip in RAM so you can listen after ending a call.
  if(recorder.capturing){const done=recorder.markEnd();if(done){done.evicted.forEach(revokeClip);renderReplay();}}
  else if(!recorder.latest&&micClipBuf.length>=10){sealFallbackClip();}
  micClipBuf=[];micFrames=0;$("replay-save").hidden=true;$("replay-save").disabled=true;
  $("mic-monitor").checked=false;capture.setMonitor(false);
  flush(player.epoch+1);
  if(ctx&&ctx.state!=="closed")await ctx.close();ctx=null;node=null;
  if(socket){if(socket.readyState===1)control("stream.end");socket.close();socket=null;}
  connected=false;micActive=false;$("mic-label").textContent="Start speaking";autoStart=false;consentAccepted=false;resetting=false;externalAudio=configuredExternal;$("mic-meter").hidden=true;$("mic-level").value=0;$("speech-language").disabled=false;connect.hidden=false;$("text-connect").hidden=false;$("text-connect").disabled=false;start.hidden=true;stop.hidden=true;$("calendar-details").hidden=true;$("calendar-panel").hidden=true;$("confirm-booking").disabled=true;$("request-cancel").disabled=true;$("cloud-consent").hidden=!configuredExternal;$("allow-cloud").checked=false;connect.disabled=false;start.disabled=true;stop.disabled=true;read.disabled=true;send.disabled=true;cancel.disabled=true;
  setStatus("Call ended");$("call-hint").textContent="Start a new call whenever you are ready.";
}
async function loginAccount(demo=false){
  const alias=authMode==="managed"?$("managed-alias").value:$("alias").value;
  const code=demo?({"customer-a":"demo-a-2468","customer-b":"demo-b-8642"}[alias]||""):$("code").value;
  try{const r=await fetch("/v1/demo/login",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({alias,access_code:code})});
    $("identity").textContent=r.ok?(authMode==="managed"?"Signed in to managed account.":"Signed in to fictional account."):"Sign-in failed; check access credentials.";
    if(r.ok){signedIn=true;$("code").value="";pendingTurn=null;$("account-fields").hidden=true;$("demo-hint").hidden=true;$("logout").hidden=false;$("call-hint").textContent="You are signed in. Choose a language and start a call.";}
    return r.ok;
  }catch{$("identity").textContent="Local server unavailable.";return false;}
}
$("login").addEventListener("click",()=>void loginAccount());
$("logout").addEventListener("click",async()=>{await end();clearReplays();try{const r=await fetch("/v1/customer/logout",{method:"POST",headers:{"Content-Type":"application/json"},body:"{}"});if(r.ok){signedIn=false;call=null;pendingTurn=null;$("identity").textContent="Signed out.";$("account-fields").hidden=false;$("demo-hint").hidden=authMode==="managed";$("logout").hidden=true;}}catch{$("identity").textContent="Sign-out request failed.";}});
async function connectCall(useVoice){
  if(connect.disabled)return;
  await modeReady;
  if(useVoice&&configuredSpeech==="off"&&modeKnown){setStatus("Speech recognition is disabled.");$("call-hint").textContent="Restart VoxPilot with --sarvam-speech, or use text instead.";return;}
  if(useVoice&&configuredExternal&&!$("allow-cloud").checked){setStatus("Please allow speech processing first.");$("allow-cloud").focus();return;}
  autoStart=useVoice;
  // Start output from the user's click; microphone still waits for consent acknowledgment.
  if(useVoice)try{await prepareOutput();}catch{}
  const current=++generation;connect.disabled=true;$("text-connect").disabled=true;stop.disabled=false;stop.hidden=false;acks=0;call=null;$("speech-language").disabled=true;setStatus("Connecting...");
  try{
    await modeReady;
    if(modeKnown&&requiresAccount&&authMode==="demo"&&!signedIn){if(!await loginAccount(!$("code").value)){await end();setStatus("Demo sign-in failed. Check the account.");return;}}
    if(current!==generation)return;
    const r=await fetch("/v1/calls",{method:"POST",headers:{"Content-Type":"application/json"},body:"{}"});
    if(!r.ok){await end();setStatus("Could not open call. If using persistent mode, sign in first.");return;}show(await r.json());
    if(pendingTurn&&pendingTurn.call!==call.call_id)pendingTurn=null;
    if(current!==generation)return;
    const ws=new WebSocket(`${location.protocol==="https:"?"wss":"ws"}://${location.host}/v1/calls/${call.call_id}/audio`);
    ws.binaryType="arraybuffer";socket=ws;
    ws.onopen=()=>control("hello",{version:1,input_rate:16000,output_rate:24000,recognition_language:$("speech-language").value});
    ws.onmessage=async({data})=>{
      if(current!==generation)return;
      if(data instanceof ArrayBuffer){player.frame(data);return;}
      const m=JSON.parse(data);
      if(m.type==="hello"){connected=true;connect.hidden=true;$("text-connect").hidden=true;start.hidden=false;$("calendar-details").hidden=m.schedule_mode!=="service";$("calendar-panel").hidden=m.schedule_mode!=="service";if(m.schedule_mode==="service"){const today=new Intl.DateTimeFormat("en-CA",{timeZone:"Asia/Kolkata",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date());$("service-date").min=today;$("service-date").value=today;void findSlots();}speechMode=m.speech_mode||"off";externalAudio=Boolean(m.external_audio);$("cloud-consent").hidden=!externalAudio;$("provider-consent").textContent="I consent to transmitting fictional speech and, if enabled, reply text to "+m.speech_provider+" for speech processing.";control("voice.auto",{enabled:$("auto-voice").checked});player.epoch=-1;player.active=false;inputEpoch=m.input_epoch;consentAccepted=!externalAudio;start.disabled=externalAudio||speechMode==="off";read.disabled=false;send.disabled=false;cancel.disabled=false;setStatus("Connected; microphone off");
        $("voice-provider").textContent=speechMode==="sarvam"?"Voice & speech: Sarvam AI":speechMode==="off"?"Speech recognition is off":("Speech: "+speechMode);
        if(externalAudio&&$("allow-cloud").checked)control("audio.consent",{accepted:true});
        else if(autoStart&&!externalAudio&&speechMode!=="off")start.click();
      }
      else if(m.type==="frame.ack"){count.textContent=`${++acks} acknowledged packets`;}
      else if(m.type==="transcript.partial"){$("candidate").textContent="Interim: "+m.text;}
      else if(m.type==="recognizer.fallback"){setStatus("Cloud speech unavailable; local fallback.");}
      else if(m.type==="transcript.final"){
        recorder.attachTranscript(m);renderReplay();
        $("candidate").textContent=m.uncertain?"Uncertain - please repeat: "+m.text:m.text;
        if(m.requires_review&&m.text){draft.value=m.text;setStatus(m.uncertain?"Please review what I heard":"Review the recognized message, then send");}else if(!m.text){setStatus("I did not catch that. Please speak again.");}
      }else if(m.type==="voice.state"){show(m.state);draft.value="";}
      else if(m.type==="audio.consent"){
        consentAccepted=m.accepted;start.disabled=!m.accepted||micActive||resetting||speechMode==="off";
        if(!m.accepted){await capture.stop();micActive=false;$("mic-label").textContent="Start speaking";resetting=true;start.disabled=true;control("input.reset");setStatus("Microphone off — consent withdrawn");}
        else if(autoStart&&!start.disabled)start.click();
      }else if(m.type==="input.reset.ok"){recorder.abortUtterance();inputEpoch=m.input_epoch??m.epoch;resetting=false;start.disabled=!consentAccepted||speechMode==="off";}
      else if(m.type==="voice.auto"){if(!m.enabled&&$("auto-voice").checked){$("auto-voice").checked=false;setStatus("Voice recognition unavailable. You can still type.");}}
      else if(m.type==="speech.start"){if(player.active){flush(player.epoch);control("reply.cancel");}stopReplay();micClipBuf=[];recorder.markStart();$("replay-save").hidden=false;$("replay-save").disabled=false;$("replay-note").textContent="Capturing your speech… pause when finished (or click Save clip).";setStatus("Listening");}
      else if(m.type==="speech.end"){const done=recorder.markEnd();if(done){done.evicted.forEach(revokeClip);renderReplay();}micClipBuf=[];setStatus("Processing final speech");}
      else if(m.type==="reply.start")await output(m);
      else if(m.type==="reply.cancel")flush(m.playback_epoch);
      else if(m.type==="reply.end"&&node)node.port.postMessage({type:"end",epoch:m.playback_epoch});
      else if(m.type==="error"){
        if(m.code==="STREAM_TTS_UNAVAILABLE"||m.code==="VOICE_CONSENT_REQUIRED"){
          flush(player.epoch);setStatus(m.code==="VOICE_CONSENT_REQUIRED"?"Allow speech processing to hear replies":"Sarvam voice unavailable — answer shown as text");$("voice-provider").textContent="No substitute voice was played.";
        }else if(m.code==="ASR_UNAVAILABLE"||m.code==="STREAM_ASR_UNAVAILABLE"){setStatus("Speech recognition unavailable — please retry or type.");}
        else if(m.code==="SEQUENCE_GAP"||m.code==="QUEUE_OVERFLOW"){await capture.stop();micActive=false;$("mic-label").textContent="Start speaking";inputEpoch=m.epoch;start.disabled=!consentAccepted||speechMode==="off";setStatus("Audio interrupted — press Start speaking to retry.");}
        else if(m.code==="UTTERANCE_TRUNCATED"){recorder.abortUtterance();setStatus("Please speak a shorter phrase, then pause.");}
        else setStatus("Voice connection error: "+m.code);
      }
    };
    ws.onclose=()=>{if(current===generation)void end();};
    ws.onerror=()=>{if(current===generation)void end();};
  }catch{await end();setStatus("Local audio server unavailable.");}
}
connect.addEventListener("click",()=>void connectCall(true));
$("text-connect").addEventListener("click",()=>void connectCall(false));
async function findSlots(){
  if(!call||!$("service-date").value)return;
  $("slot-list").replaceChildren();$("slot-status").textContent="Checking capacity…";
  try{const params=new URLSearchParams({day:$("service-date").value,service:$("service-kind").value});const r=await fetch("/v1/calls/"+call.call_id+"/availability?"+params);if(!r.ok)throw Error();const data=await r.json();
    $("calendar-name").textContent=data.center+" · "+data.timezone;
    const select=$("service-kind"),selected=select.value; select.replaceChildren();for(const [id,service] of Object.entries(data.services)){const option=document.createElement("option");option.value=id;option.textContent=service.name+" · "+service.minutes+" min";select.append(option);}select.value=selected;
    $("slot-status").textContent=data.slots.length?data.slots.length+" available times":"No availability. Choose another date or service.";
    for(const slot of data.slots){const b=document.createElement("button");b.textContent=slot.start.slice(11,16)+"–"+slot.end.slice(11,16);b.title=slot.label;b.addEventListener("click",()=>{draft.value="book "+slot.slot;draft.focus();$("draft").scrollIntoView({block:"nearest"});setStatus("Review the appointment request, then send.");});$("slot-list").append(b);}
  }catch{$("slot-status").textContent="Could not load availability.";}
}
$("find-slots").addEventListener("click",()=>void findSlots());
$("confirm-booking").addEventListener("click",()=>{if(call?.pending&&!pendingTurn){draft.value="yes";send.click();}});
$("request-cancel").addEventListener("click",()=>{if(call?.booking&&!pendingTurn){draft.value="cancel";send.click();}});
$("allow-cloud").addEventListener("change",()=>{
  if(!$("allow-cloud").checked){autoStart=false;if(micActive)void capture.stop();}
  control("audio.consent",{accepted:$("allow-cloud").checked});
});
$("auto-voice").addEventListener("change",()=>control("voice.auto",{enabled:$("auto-voice").checked}));
start.addEventListener("click",async()=>{if(!connected||micActive||start.disabled)return;autoStart=false;start.disabled=true;try{await prepareOutput();}catch{}void capture.start(socket,inputEpoch);});
read.addEventListener("click",async()=>{try{await prepareOutput();}catch{}control("reply.read");});
cancel.addEventListener("click",()=>{flush(player.epoch);control("reply.cancel");});
send.addEventListener("click",async()=>{
  if(!call||!draft.value.trim())return;
  send.disabled=true;flush(player.epoch);control("reply.cancel");
  const body=pendingTurn?.call===call.call_id?pendingTurn.body:{event_id:crypto.randomUUID(),version:call.version,text:draft.value};
  $("candidate").textContent=body.text;
  pendingTurn={call:call.call_id,body};
  try{
    const r=await fetch(`/v1/calls/${call.call_id}/turns`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
    if(r.ok){pendingTurn=null;show(await r.json());draft.value="";if($("auto-read").checked){try{await prepareOutput();}catch{}control("reply.read");}}
    else if(r.status<500){pendingTurn=null;const latest=await fetch(`/v1/calls/${call.call_id}`);if(latest.ok)show(await latest.json());setStatus("Review latest proposal before trying again.");}
    else setStatus("Server unavailable. Retry same event using Send reviewed text.");
  }catch{setStatus("Connection lost. Retry same event; do not create a new confirmation.");}
  finally{send.disabled=false;}
});
draft.addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.isComposing&&!send.disabled){e.preventDefault();send.click();}});
stop.addEventListener("click",()=>void end());window.addEventListener("pagehide",()=>{clearReplays();void end();});

// First-time help is browser-local; opening the tour never starts a call.
const guide=$("guide-dialog"),guideKey="voxpilot.customer.guide.v1";
const tour=[
 ["Choose your voice","Pick a language and decide how you want to talk.",[
  ["Language","English, Tamil, or Auto / Tanglish for mixed speech."],
  ["Speech processing consent","Allow the configured speech provider only if you want external speech processing."],
  ["Start voice call","Connects the session and asks Chrome for microphone access."],
  ["Use text instead","Opens the same appointment workflow without a microphone."]]],
 ["Talk naturally","The center panel tells you what the assistant is doing.",[
  ["Live waveform and microphone level","Bars grow or shrink with actual sound; speak clearly and pause after your request."],
  ["Mic on / Start speaking","Mic on means capture is active. Start speaking retries the microphone when needed."],
  ["End call","Stops the microphone and audio; a confirmed booking remains saved."]]],
 ["Check the conversation","You stay in control of what the system understood.",[
  ["Your last message & Play my speech","Shows recognized speech with an in-memory replay button, waveform, loudness and SNR badges. Never saved to disk."],
  ["VoxPilot","Shows the assistant's reply even if audio is unavailable."],
  ["Type or review / Send","Correct misheard words, type a request, and send; Enter also works."]]],
 ["Review your appointment","A proposed time is not a booking.",[
  ["Proposed time","Check the date, time and service before confirming."],
  ["Confirm appointment (green)","Confirms only the current proposal. Never confirm an incorrect time."],
  ["Confirmed booking (green card)","Shows the saved reservation; Request cancellation (red) starts a cancellation request."]]],
 ["Find a time manually","You can still browse availability without relying on speech.",[
  ["Browse available times","Opens the service center calendar."],
  ["Date / Service / Find times","Choose appointment date and service type; the amber button checks capacity."],
  ["Time buttons","Select an available slot; review the prepared message and send it."]]],
 ["Accounts and controls","Extra settings are available, without cluttering the main call.",[
  ["Customer account / Sign in / Sign out","Demo mode selects a fictional customer automatically; managed customers use their own account."],
  ["Voice & troubleshooting settings","Hands-free mode, automatic reply reading, Read reply aloud, Stop speaking, and packet diagnostics."],
  ["Operator dashboard","Separate staff view for calls, appointments, escalations and quality metrics."],
  ["Page guide","Open this guide again any time."]]]
];
let guideStep=-1;
function rememberGuide(){try{localStorage.setItem(guideKey,"seen");}catch{}}
function finishGuide(){rememberGuide();guide.close();}
function renderGuide(index){
  guideStep=index;
  const [title,description,keys]=tour[index];
  $("guide-choice").hidden=true;$("guide-steps").hidden=false;
  $("guide-kicker").textContent="QUICK TOUR · "+(index+1)+" / "+tour.length;
  $("guide-title").textContent=title;$("guide-description").textContent=description;
  $("guide-keys").replaceChildren(...keys.map(([key,detail])=>{
    const li=document.createElement("li"),strong=document.createElement("strong");
    strong.textContent=key;li.append(strong,document.createTextNode(detail));return li;
  }));
  $("guide-progress").replaceChildren(...tour.map((_,i)=>{const b=document.createElement("b");if(i<=index)b.className="done";return b;}));
  $("guide-back").disabled=index===0;$("guide-next").textContent=index===tour.length-1?"Start exploring":"Next";
  $("guide-next").focus();
}
function openGuide(){
  guideStep=-1;$("guide-choice").hidden=false;$("guide-steps").hidden=true;
  $("guide-kicker").textContent="WELCOME TO VOXPILOT";$("guide-title").textContent="Have we met before?";
  $("guide-description").textContent="New here? Take a quick tour of the voice assistant, booking controls and dashboard.";
  if(!guide.open)guide.showModal();$("guide-new").focus();
}
$("guide-open").addEventListener("click",openGuide);
$("guide-new").addEventListener("click",()=>renderGuide(0));
$("guide-returning").addEventListener("click",finishGuide);
$("guide-close").addEventListener("click",finishGuide);
$("guide-skip").addEventListener("click",finishGuide);
$("guide-next").addEventListener("click",()=>guideStep===tour.length-1?finishGuide():renderGuide(guideStep+1));
$("guide-back").addEventListener("click",()=>{if(guideStep>0)renderGuide(guideStep-1);});
guide.addEventListener("cancel",rememberGuide);
try{if(!localStorage.getItem(guideKey))openGuide();}catch{openGuide();}
