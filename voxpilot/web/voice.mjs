// Browser adapters never choose a remote voice or fall back to cloud dictation.
// A monotonic epoch makes delayed speech callbacks from older turns harmless.
export class Playback {
  constructor(env, onChange) {
    this.env = env;
    this.onChange = onChange;
    this.epoch = 0;
    this.active = false;
  }

  stop() {
    this.epoch += 1;
    if (this.active) this.env.speechSynthesis?.cancel();
    this.active = false;
    this.onChange(false, "");
  }

  play(text, language) {
    this.stop();
    const synth = this.env.speechSynthesis;
    const locale = language === "ta" ? "ta" : "en";
    const voice = synth?.getVoices().find(v =>
      v.localService === true && v.lang.toLowerCase().split(/[-_]/)[0] === locale
    );
    if (!voice || !this.env.SpeechSynthesisUtterance) {
      this.onChange(false, "No local voice is available for this reply. Use the transcript.");
      return;
    }
    const epoch = this.epoch;
    const utterance = new this.env.SpeechSynthesisUtterance(text);
    utterance.lang = voice.lang;
    utterance.voice = voice;
    const end = (message) => {
      if (epoch !== this.epoch || !this.active) return;
      this.active = false;
      this.onChange(false, message);
    };
    utterance.onend = () => end("");
    utterance.onerror = () => end("Playback failed. The transcript is still available.");
    this.active = true;
    this.onChange(true, language === "mix" ? "Reading Tanglish with a local English voice." : "");
    try { synth.speak(utterance); } catch { end("Playback is unavailable."); }
  }
}

export class Dictation {
  constructor(env, onChange, onDraft) {
    this.env = env;
    this.onChange = onChange;
    this.onDraft = onDraft;
    this.epoch = 0;
    this.active = false;
    this.engine = null;
  }

  stop(message = "") {
    this.epoch += 1;
    const engine = this.engine;
    this.engine = null;
    this.active = false;
    try { engine?.abort(); } catch { /* already stopped */ }
    this.onChange(false, message);
  }

  async start(lang) {
    this.stop();
    const R = this.env.SpeechRecognition || this.env.webkitSpeechRecognition;
    const fail = "On-device dictation is unavailable for this language. Type or use a time button.";
    if (!R || typeof R.available !== "function" || !("processLocally" in R.prototype)) {
      this.stop(fail);
      return;
    }
    const epoch = this.epoch;
    this.active = true;
    this.onChange(true, "Checking the local language pack…");
    try {
      const availability = await R.available({langs: [lang], processLocally: true});
      if (epoch !== this.epoch) return;
      if (availability !== "available") {
        this.stop(fail);
        return;
      }
      const rec = new R();
      this.engine = rec;
      rec.lang = lang;
      rec.processLocally = true;
      if (rec.processLocally !== true) {
        this.stop(fail);
        return;
      }
      rec.continuous = false;
      rec.interimResults = false;
      rec.onresult = event => {
        if (epoch !== this.epoch) return;
        const result = event.results[event.resultIndex];
        if (result?.isFinal && result[0]?.transcript) {
          this.onDraft(result[0].transcript);
          this.stop("Review the draft, then press Send. Nothing has been booked yet by this turn.");
        }
      };
      rec.onend = () => { if (epoch === this.epoch) this.stop("Dictation stopped."); };
      rec.onerror = () => { if (epoch === this.epoch) this.stop("Could not hear a phrase. Type instead."); };
      this.onChange(true, "Listening on this device. Press the microphone again to stop.");
      rec.start();
    } catch {
      if (epoch === this.epoch) this.stop(fail);
    }
  }
}
