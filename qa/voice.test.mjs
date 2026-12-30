import {test} from "node:test";
import assert from "node:assert/strict";
import {Playback, Dictation} from "../voxpilot/web/voice.mjs";

function playback(voices) {
  const turns = [], states = [], cancels = [];
  const env = {
    SpeechSynthesisUtterance: class { constructor(text) { this.text = text; } },
    speechSynthesis: {
      getVoices: () => voices,
      speak: utterance => turns.push(utterance),
      cancel: () => cancels.push(true)
    }
  };
  const actor = new Playback(env, (active, message) => states.push([active, message]));
  return {actor, turns, states, cancels};
}
const en = {lang: "en-IN", localService: true};

test("starting a new reply interrupts the old one and drops late end/error events", () => {
  const {actor, turns, states, cancels} = playback([en]);
  actor.play("Friday?", "en");
  actor.play("Saturday?", "en");
  assert.equal(cancels.length, 1);
  assert.equal(turns[1].text, "Saturday?");
  const count = states.length;
  turns[0].onend();
  turns[0].onerror();
  assert.equal(states.length, count);
  assert.equal(actor.active, true);
  turns[1].onend();
  assert.equal(actor.active, false);
});

test("manual stop is safe to repeat", () => {
  const {actor, turns, cancels} = playback([en]);
  actor.play("Select a time", "en");
  actor.stop();
  actor.stop();
  turns[0].onend();
  assert.equal(cancels.length, 1);
  assert.equal(actor.active, false);
});

test("no remote substitute for missing Tamil voice", () => {
  const {actor, turns, states} = playback([en,{lang:"ta-IN", localService:false}]);
  actor.play("சரி", "ta");
  assert.equal(turns.length, 0);
  assert.match(states.at(-1)[1], /No local voice/);
});

test("Tamil reply selects a matching local voice", () => {
  const {actor, turns} = playback([en,{lang:"ta-IN", localService:true}]);
  actor.play("சரி", "ta");
  assert.equal(turns[0].voice.lang, "ta-IN");
});

function dictation(available) {
  const starts = [], states = [], drafts = [];
  class Recognition {
    static available(args) {
      assert.equal(args.processLocally,true);
      return available(args);
    }
    start() { starts.push(this); }
    abort() { this.aborted=true; }
  }
  Recognition.prototype.processLocally = false;
  const actor = new Dictation({SpeechRecognition:Recognition},
    (active, message) => states.push([active,message]), text => drafts.push(text));
  return {actor, starts, states, drafts};
}

test("unavailable local language pack never opens a microphone", async () => {
  const {actor, starts, states} = dictation(async () => "downloadable");
  await actor.start("ta-IN");
  assert.equal(starts.length,0);
  assert.match(states.at(-1)[1], /unavailable/);
});

test("stopping during capability check suppresses delayed microphone start", async () => {
  let resolve;
  const ready = new Promise(r => { resolve = r; });
  const {actor, starts} = dictation(() => ready);
  const request = actor.start("en-US");
  actor.stop();
  resolve("available");
  await request;
  assert.equal(starts.length,0);
});

test("only a final recognition produces an editable draft", async () => {
  const {actor, starts, drafts} = dictation(async () => "available");
  await actor.start("ta-IN");
  assert.equal(starts[0].processLocally, true);
  const result = [{transcript:"சரி"}];
  result.isFinal = false;
  const event = {resultIndex:0, results:[result]};
  starts[0].onresult(event);
  assert.equal(drafts.length, 0);
  result.isFinal = true;
  starts[0].onresult(event);
  starts[0].onresult(event);
  assert.deepEqual(drafts, ["சரி"]);
  assert.equal(starts[0].aborted,true);
  assert.equal(actor.active,false);
});

test("a late final after cancellation cannot replace the user's draft", async () => {
  const {actor, starts, drafts} = dictation(async () => "available");
  await actor.start("en-US");
  actor.stop();
  const final = Object.assign([{transcript:"yes"}], {isFinal:true});
  starts[0].onresult({resultIndex:0,results:[final]});
  assert.equal(drafts.length,0);
});
