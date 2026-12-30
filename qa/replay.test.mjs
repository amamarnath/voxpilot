import {test} from "node:test";
import assert from "node:assert/strict";
import {encodeWav, measureAudio, UtteranceRecorder} from "../voxpilot/web/replay.mjs";

function makeToneFrame(amplitude, samples = 320) {
  const buf = new ArrayBuffer(samples * 2);
  const pcm = new Int16Array(buf);
  for (let i = 0; i < samples; i++) {
    pcm[i] = Math.round(amplitude * Math.sin((2 * Math.PI * 440 * i) / 16000));
  }
  return buf;
}

test("encodeWav produces valid 16kHz mono PCM16 RIFF header", () => {
  const f1 = makeToneFrame(8000);
  const f2 = makeToneFrame(8000);
  const wav = encodeWav([f1, f2], 16000);
  const view = new DataView(wav);
  assert.equal(wav.byteLength, 44 + 1280);
  const tag = (off) => String.fromCharCode(view.getUint8(off), view.getUint8(off + 1), view.getUint8(off + 2), view.getUint8(off + 3));
  assert.equal(tag(0), "RIFF");
  assert.equal(tag(8), "WAVE");
  assert.equal(tag(12), "fmt ");
  assert.equal(view.getUint16(20, true), 1); // PCM
  assert.equal(view.getUint16(22, true), 1); // Mono
  assert.equal(view.getUint32(24, true), 16000);
  assert.equal(view.getUint16(34, true), 16);
  assert.equal(tag(36), "data");
  assert.equal(view.getUint32(40, true), 1280);
});

test("measureAudio computes duration, loudness, clipping and 32 normalized peaks", () => {
  const clean = measureAudio([makeToneFrame(10000), makeToneFrame(10000)], 16000, 32);
  assert.equal(clean.durationMs, 40);
  assert.equal(clean.peaks.length, 32);
  assert.ok(clean.rmsDbfs > -20 && clean.rmsDbfs < 0);
  assert.equal(clean.clippingRatio, 0);

  const clipped = measureAudio([makeToneFrame(32767)], 16000, 32);
  assert.ok(clipped.clippingRatio > 0);
});

test("UtteranceRecorder keeps pre-roll, attaches transcripts, evicts old clips, and clears RAM", () => {
  const rec = new UtteranceRecorder({maxFrames: 100, preRollFrames: 3, maxClips: 2, sampleRate: 16000});
  for (let i = 0; i < 5; i++) rec.pushFrame(makeToneFrame(100)); // pre-roll keeps last 3
  rec.markStart();
  rec.pushFrame(makeToneFrame(9000));
  rec.pushFrame(makeToneFrame(9000));
  const done = rec.markEnd();
  assert.ok(done && done.clip);
  assert.equal(done.clip.durationMs, 100); // 3 pre-roll + 2 active frames = 5 * 20ms
  assert.equal(done.evicted.length, 0);

  rec.attachTranscript({text: "Saturday morning", language: "en", confidence: 0.91, uncertain: false, elapsed_ms: 410});
  assert.equal(rec.latest.text, "Saturday morning");
  assert.equal(rec.latest.confidence, 0.91);

  // Fill beyond maxClips (2)
  rec.markStart(); rec.pushFrame(makeToneFrame(6000)); rec.markEnd();
  const third = rec.markStart() || (rec.pushFrame(makeToneFrame(6000)), rec.markEnd());
  assert.equal(rec.clips.length, 2);
  assert.equal(third.evicted.length, 1);

  rec.setEnabled(false);
  assert.equal(rec.clips.length, 0);
  assert.equal(rec.latest, null);
});
