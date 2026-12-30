import {Playback, Dictation} from "/voice.mjs";

const $ = id => document.getElementById(id);
const slots = {
  fri10: ["Friday 10 AM", "Fri 8 · 10 AM"], fri15: ["Friday 3 PM", "Fri 8 · 3 PM"],
  sat10: ["Saturday 10 AM", "Sat 9 · 10 AM"], sat15: ["Saturday 3 PM", "Sat 9 · 3 PM"]
};
const names = {en: "English", ta: "Tamil", mix: "Tanglish"};
const events = {
  ASK_BOOK: "Proposed time", ASK_MOVE: "Proposed a new time", ASK_CANCEL: "Requested cancellation",
  BOOKED: "Booking confirmed", CANCELLED: "Booking cancelled", MOVED: "Booking moved",
  SAME: "Already booked", NO_CHANGE: "Kept current state", NEED_OFFER: "No active proposal",
  NOT_BOOKED: "No booking to cancel", HANDOFF: "Paused for staff", OPTIONS: "Showed slots",
  CLARIFY: "Asked for clarification", TAKEN: "Time unavailable", EXPIRED: "Proposal expired"
};
const guide = [
  ["1 · Try Friday 10 AM", "Book a bike service for Friday at 10 AM."],
  ["2 · Switch to Saturday", "Wait, Saturday morning ku change pannunga."],
  ["3 · Confirm in Tamil", "சரி"]
];
const defaults = $("notice").textContent;
let state, busy = false, retryData = null;
function notice(message) { $("notice").textContent = message || defaults; }
const speaker = new Playback(window, (active, msg) => {
  $("play").querySelector("span").textContent = active ? "Stop" : "Read reply";
  $("mode").textContent = active ? "PLAYING LOCALLY" : "TEXT MODE";
  $("bars").classList.toggle("active", active);
  notice(msg);
});
const mic = new Dictation(window, (active, msg) => {
  $("mic").setAttribute("aria-label", active ? "Stop dictation" : "Start on-device dictation");
  $("mic").classList.toggle("recording", active);
  $("mode").textContent = active ? "DICTATION" : "TEXT MODE";
  notice(msg);
}, text => { $("text").value = text; $("text").focus(); });

function stopVoice() { speaker.stop(); mic.stop(); }
function update() {
  const disabled = busy || !state || state.paused || !!retryData;
  document.querySelectorAll("[data-slot],#text,#send,#cancel,#mic,#staff,#voiceLang").forEach(
    el => { el.disabled = disabled; }
  );
  $("step").disabled = disabled || !!state?.booking;
  $("step").hidden = Boolean(state?.booking || state?.paused);
  $("confirm").disabled = $("decline").disabled = disabled || !state?.pending;
  $("play").disabled = busy || !state;
  $("reset").disabled = busy;
  $("retry").hidden = !retryData;
  $("retry").disabled = busy;
  $("cancel").hidden = !state?.booking || state?.paused || state?.pending === "cancel";
  if (!state) return;
  const index = state.pending === "fri10" ? 1 : state.pending === "sat10" ? 2 : 0;
  $("step").textContent = guide[index][0];
  $("step").dataset.step = index;
  $("proposed").textContent = state.paused ? "Staff review" : state.pending === "cancel" ?
    "Cancel booking" : slots[state.pending]?.[1] || "Choose a time";
  $("confirmed").textContent = slots[state.booking]?.[1] || "No booking";
  $("confirm").textContent = state.pending === "cancel" ? "Confirm cancellation" : "Confirm";
  $("count").textContent = String(state.version) + (state.version === 1 ? " turn" : " turns");
  document.querySelectorAll("[data-slot]").forEach(btn => {
    const slot = btn.dataset.slot;
    btn.dataset.mark = slot === state.booking ? "booked" : slot === state.pending ? "proposed" : "";
    btn.setAttribute("aria-label", slots[slot][0] + (btn.dataset.mark ? " " + btn.dataset.mark : ""));
  });
}
function bubble(mine, text, lang) {
  const el = document.createElement("div");
  el.className = mine ? "entry mine" : "entry";
  const who = document.createElement("small");
  who.textContent = (mine ? "You" : "VoxPilot") + "  ·  " + names[lang];
  const body = document.createElement("div");
  body.className = "bubble";
  body.lang = lang === "ta" ? "ta" : "en";
  body.textContent = text;
  el.append(who, body);
  $("log").append(el);
  $("log").scrollTop = $("log").scrollHeight;
}
function addEvent() {
  const list = $("events");
  if (state.version === 1) list.replaceChildren();
  const item = document.createElement("li");
  const num = document.createElement("span");
  num.textContent = String(state.version).padStart(2, "0");
  const stamp = ["ASK_MOVE", "ASK_BOOK"].includes(state.code) ? state.pending :
    ["MOVED", "BOOKED"].includes(state.code) ? state.booking : null;
  item.append(num, events[state.code] + (stamp ? " · " + slots[stamp][1] : ""));
  list.prepend(item);
  list.scrollTop = 0;
}
async function post(path, data) {
  const response = await fetch(path, {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify(data), signal: AbortSignal.timeout(9000)
  });
  const result = await response.json();
  if (!response.ok) throw Object.assign(new Error(result.error), {status: response.status});
  return result;
}
async function reset() {
  if (busy) return;
  stopVoice();
  busy = true;
  update();
  try {
    state = await post("/demo/calls", {});
    retryData = null;
    $("text").value = "";
    $("log").replaceChildren();
    const item = document.createElement("li");
    item.textContent = "Waiting for your first message";
    $("events").replaceChildren(item);
    bubble(false, state.reply, state.language);
    notice("");
  } catch { notice("The local demo is offline. Start the server and click New call."); }
  finally { busy = false; update(); }
}
async function send(text, existing = null) {
  if (busy || !state || state.paused || (retryData && !existing) || !text.trim()) return;
  stopVoice();
  busy = true;
  update();
  const payload = existing || {
    call_id: state.call_id, event_id: crypto.randomUUID(), version: state.version, text
  };
  try {
    state = await post("/demo/turns", payload);
    retryData = null;
    $("text").value = "";
    bubble(true, text, state.language);
    bubble(false, state.reply, state.language);
    addEvent();
    if (state.paused) notice("This session is paused. Start a new call to try another example.");
    else if (state.pending) notice("Confirm within two minutes, decline, or choose another time.");
    else notice("");
  } catch (error) {
    if (!error.status || error.status >= 500) {
      retryData = payload;
      notice("No receipt arrived. Retry this turn to recover the original result.");
    } else { retryData = null; notice(error.message); }
  } finally { busy = false; update(); }
}

$("turn").onsubmit = event => { event.preventDefault(); send($("text").value); };
$("reset").onclick = reset;
$("step").onclick = () => send(guide[Number($("step").dataset.step)][1]);
$("confirm").onclick = () => send("Yes");
$("decline").onclick = () => send("No");
$("cancel").onclick = () => send("Cancel my appointment");
$("staff").onclick = () => send("Staff");
$("retry").onclick = () => { if (retryData) send(retryData.text, retryData); };
$("play").onclick = () => {
  mic.stop();
  if (speaker.active) speaker.stop();
  else speaker.play(state.reply, state.language);
};
$("mic").onclick = () => {
  speaker.stop();
  if (mic.active) mic.stop("Dictation stopped.");
  else mic.start($("voiceLang").value);
};
$("text").oninput = stopVoice;
$("voiceLang").onchange = stopVoice;
window.addEventListener("pagehide", stopVoice);
document.addEventListener("visibilitychange", () => { if (document.hidden) stopVoice(); });
document.querySelectorAll("[data-slot]").forEach(
  btn => { btn.onclick = () => send(slots[btn.dataset.slot][0]); }
);
for (let i = 0; i < 59; i++) {
  const bar = document.createElement("b");
  bar.style.height = String(8 + Math.abs(Math.sin(i * 0.82) * Math.sin(i * 0.17)) * 69) + "%";
  $("bars").append(bar);
}
reset();
