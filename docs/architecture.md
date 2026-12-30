# Architecture

Browser capture -> 16 kHz PCM frames -> authenticated WebSocket -> bounded stream queue -> utterance segmentation -> separate local CPU ASR worker -> reviewed transcript -> typed intent planner -> deterministic confirmation policy -> SQLite ledger -> validated reply -> local voice playback.

The transport negotiates input and playback epochs. The interruption path cancels previous output, increments the epoch and drops late frames or callbacks. A completed readback is tied to the same proposal revision. Recognition defaults to a reviewed candidate. The opt-in hands-free mode applies known reliable phrases only; a voice yes needs a completed readback of the same current revision and an unexpired pending proposal. A separate optional cloud recognizer needs startup permission and browser consent. Uncertain and unknown phrases are still drafts.

A proposal is provisional and expires after 120 seconds. A new slot replaces the proposed slot and increments revision. Explicit confirmation for the current proposal may commit; a stale revision conflicts. A lost response can be retried using the original event ID and fingerprint. The ledger's unique shop/slot key prevents double booking. State and receipts are durable in the persistent profile. The operator can atomically claim/release handoff tickets. Optional LangGraph wraps the same policy; its actual graph runtime passed local tests; a real provider run remains pending. Default controlled rules cannot understand arbitrary language.

The API uses scoped HTTP-only cookies. A verified fictional customer can retain a consented language preference, never inferred from an unverified name. Operator timelines expose outcome summaries; no raw transcripts or recordings. Redis is not a source of truth.

Latency points include server request completion, synthetic stream counts and worker inference elapsed time. Physical microphone-to-audio timing and linguistic quality are unmeasured. PostgreSQL infrastructure and distributed load are experimental, not certified.

## Ephemeral speech replay & DSP quality

Browser capture mirrors 16 kHz mono PCM16 frames into a bounded RAM-only `UtteranceRecorder` (`voxpilot/web/replay.mjs`) with a 240 ms pre-roll ring buffer, synced to server `speech.start` / `speech.end` events. Users can immediately replay up to 5 recent utterances as WAV blobs with a 32-bar waveform cursor, loudness (`dBFS`), SNR, duration, ASR confidence, and latency badges. Nothing is persisted to disk or uploaded externally; clips clear on Clear, End call, toggle-off, or page unload. An optional headphone-safe live mic monitor (`GainNode`) defaults to off to prevent speaker feedback.

On the server, `voxpilot/audio/quality.py` measures per-utterance RMS/peak dBFS, clipping ratio, speech ratio, and estimated SNR against an adaptive EMA noise floor inside `voxpilot/audio/segmenter.py`. Warnings (`too_quiet`, `clipped`, `high_noise`, `very_short`) attach to `transcript.final` events and increment Prometheus counters without logging raw audio.

## Observability, tracing & resilience

- **Prometheus metrics (`GET /metrics`)**: zero-dependency exposition 0.0.4 format (`voxpilot/operations/metrics.py`) with bounded-cardinality counters (`http_requests`, `asr_utterances`, `audio_quality_warnings`, `barge_in_cancels`, `rate_limited`), gauges (`active_audio_streams`, `provider_circuit_state`), and latency histograms (`stage_duration_ms`).
- **W3C Distributed Tracing (`voxpilot/operations/tracing.py`)**: parses/propagates `traceparent` headers across HTTP requests, returns `traceparent` and `x-trace-id`, and records a bounded 256-span redacted trace buffer (exposed to operators at `GET /v1/operator/traces`).
- **Token Bucket Rate Limiting (`voxpilot/operations/ratelimit.py`)**: per-client session creation and per-session turn rate limiting returning HTTP `429` with `Retry-After` headers.
- **Operator Live Events (`GET /v1/operator/events`)**: bounded async pub/sub Server-Sent Events (SSE) stream (`voxpilot/operations/events.py`) pushing redacted call, ASR, barge-in, audio-quality, and handoff events without blocking voice turns.
