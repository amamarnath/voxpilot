// Ephemeral in-memory utterance replay utilities.
// Never writes to disk, localStorage, IndexedDB, or uploads audio externally.

const FULL_SCALE = 32768;
const MIN_DBFS = -96;

function toDbfs(amplitude) {
  if (!Number.isFinite(amplitude) || amplitude <= 0) return MIN_DBFS;
  return Math.max(MIN_DBFS, Math.round(20 * Math.log10(amplitude / FULL_SCALE) * 10) / 10);
}

/**
 * Encode an array of Int16 mono PCM ArrayBuffers into a valid RIFF/WAVE ArrayBuffer.
 */
export function encodeWav(chunks, sampleRate = 16000) {
  const byteLength = chunks.reduce((sum, buf) => sum + buf.byteLength, 0);
  const out = new ArrayBuffer(44 + byteLength);
  const view = new DataView(out);
  const writeStr = (offset, str) => {
    for (let i = 0; i < str.length; i++) view.setUint8(offset + i, str.charCodeAt(i));
  };
  writeStr(0, "RIFF");
  view.setUint32(4, 36 + byteLength, true);
  writeStr(8, "WAVE");
  writeStr(12, "fmt ");
  view.setUint32(16, 16, true); // PCM chunk size
  view.setUint16(20, 1, true); // AudioFormat = PCM
  view.setUint16(22, 1, true); // Mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true); // ByteRate = sampleRate * channels * 2
  view.setUint16(32, 2, true); // BlockAlign
  view.setUint16(34, 16, true); // BitsPerSample
  writeStr(36, "data");
  view.setUint32(40, byteLength, true);
  const target = new Uint8Array(out, 44);
  let offset = 0;
  for (const buf of chunks) {
    target.set(new Uint8Array(buf), offset);
    offset += buf.byteLength;
  }
  return out;
}

/**
 * Measure loudness, peak, clipping, duration, and 32 waveform bar peaks for a clip.
 */
export function measureAudio(chunks, sampleRate = 16000, bars = 32) {
  const totalSamples = chunks.reduce((sum, buf) => sum + Math.floor(buf.byteLength / 2), 0);
  if (totalSamples === 0) {
    return {
      durationMs: 0,
      rmsDbfs: MIN_DBFS,
      peakDbfs: MIN_DBFS,
      clippingRatio: 0,
      peaks: Array(bars).fill(0),
    };
  }
  let sumSq = 0;
  let peak = 0;
  let clipped = 0;
  const binSize = Math.max(1, Math.floor(totalSamples / bars));
  const peaks = Array(bars).fill(0);
  let sampleIdx = 0;
  for (const buf of chunks) {
    const pcm = new Int16Array(buf);
    for (let i = 0; i < pcm.length; i++, sampleIdx++) {
      const s = pcm[i];
      const a = Math.abs(s);
      sumSq += s * s;
      if (a > peak) peak = a;
      if (a >= 32760) clipped++;
      const bin = Math.min(bars - 1, Math.floor(sampleIdx / binSize));
      const norm = Math.min(1, a / FULL_SCALE);
      if (norm > peaks[bin]) peaks[bin] = norm;
    }
  }
  // Normalize visual peaks relative to the clip peak while preserving quiet visibility.
  const maxPeak = Math.max(...peaks, 0.05);
  const scaledPeaks = peaks.map(p => Math.round(Math.min(1, p / maxPeak) * 1000) / 1000);
  return {
    durationMs: Math.round((totalSamples / sampleRate) * 1000),
    rmsDbfs: toDbfs(Math.sqrt(sumSq / totalSamples)),
    peakDbfs: toDbfs(peak),
    clippingRatio: Math.round((clipped / totalSamples) * 10000) / 10000,
    peaks: scaledPeaks,
  };
}

/**
 * Bounded RAM-only recorder synced to server VAD speech.start / speech.end markers.
 */
export class UtteranceRecorder {
  constructor({ maxFrames = 700, preRollFrames = 12, maxClips = 5, sampleRate = 16000 } = {}) {
    this.maxFrames = maxFrames;
    this.preRollFrames = preRollFrames;
    this.maxClips = maxClips;
    this.sampleRate = sampleRate;
    this.enabled = true;
    this.preRoll = [];
    this.active = [];
    this.capturing = false;
    this.clips = [];
    this.seq = 0;
  }

  get latest() {
    return this.clips.length ? this.clips[0] : null;
  }

  setEnabled(value) {
    this.enabled = Boolean(value);
    if (!this.enabled) this.clear();
  }

  pushFrame(buffer) {
    if (!this.enabled || !(buffer instanceof ArrayBuffer) || buffer.byteLength === 0) return;
    const copy = buffer.slice(0);
    if (this.capturing) {
      if (this.active.length < this.maxFrames) this.active.push(copy);
      return;
    }
    this.preRoll.push(copy);
    if (this.preRoll.length > this.preRollFrames) this.preRoll.shift();
  }

  markStart() {
    if (!this.enabled) return;
    this.capturing = true;
    this.active = [...this.preRoll];
    this.preRoll = [];
  }

  markEnd() {
    if (!this.enabled || !this.capturing) return null;
    this.capturing = false;
    const frames = this.active;
    this.active = [];
    if (!frames.length) return null;
    const stats = measureAudio(frames, this.sampleRate, 32);
    const clip = {
      id: ++this.seq,
      createdAt: Date.now(),
      ...stats,
      wavBuffer: encodeWav(frames, this.sampleRate),
      text: null,
      language: null,
      confidence: null,
      uncertain: false,
      elapsedMs: null,
      model: null,
      quality: null,
    };
    this.clips.unshift(clip);
    const evicted = this.clips.splice(this.maxClips);
    return { clip, evicted };
  }

  abortUtterance() {
    this.capturing = false;
    this.active = [];
  }

  attachTranscript(meta) {
    if (!this.clips.length || !meta) return null;
    const target = this.clips.find(c => c.text === null) || this.clips[0];
    target.text = typeof meta.text === "string" ? meta.text : "";
    target.language = meta.language || null;
    target.confidence = Number.isFinite(meta.confidence) ? meta.confidence : null;
    target.uncertain = Boolean(meta.uncertain);
    target.elapsedMs = Number.isFinite(meta.elapsed_ms) ? meta.elapsed_ms : null;
    target.model = meta.model || null;
    target.quality = meta.audio_quality || null;
    return target;
  }

  clear() {
    this.preRoll = [];
    this.active = [];
    this.capturing = false;
    const removed = this.clips;
    this.clips = [];
    return removed;
  }
}
