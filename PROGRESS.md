# VoxPilot progress

**Next task for dot.** Physical voice test with the caller's consent, improve Tamil intent and mixed-language accuracy with representative samples; PostgreSQL and Docker managed loopback checks passed; no production certification.

| ID | Milestone | Current status |
| --- | --- | --- |
| M0 | Local service desk, phrase parser, SQLite, web UI and tests | Verified locally with the constraints below |
| M1 | FastAPI service and authenticated session boundary | Passed local checks |
| M2 | Audio capture, WebSocket framing and replay | Passed synthetic transport checks |
| M3 | Real speech recognition and multilingual evaluation | Local model verified; small evaluation has high error rates |
| M4 | Speech output, natural interruptions and latency measurement | Real synthetic end-to-end voice passed; physical audio pending |
| M5 | LangGraph decisions and controlled tools | Actual live Groq check passed 2/3 synthetic workflows |
| M6 | Persistent booking, verified customers, preferences and handoff | Passed local checks |
| M7 | Operator dashboard and conversation quality checks | Passed local browser and synthetic evaluation |
| M8 | Reliability, privacy, load and deployment profile | Native and managed Docker/PostgreSQL checks passed |
| M9 | Fresh-install verification and portfolio demo | Fresh local release checks passed |

## M0 evidence

- Run `uv run --locked python -m scripts.verify --require-node`. The delivered checkpoint passed 30 Python tests and eight Node tests. Four example conversations cover 17 scripted turns. The Node tests use controlled doubles for browser speech events.
- The two-caller race committed one booking. The other caller received `TAKEN`. A failed move kept the original slot. A replay recovered the same receipt.
- The browser workflow was checked in headless Chromium at 1366 and 390 CSS pixels. It covered a language switch, confirmation, rescheduling, declining cancellation, cancelling, a Tamil message, staff pause and reset.
- During testing, a Windows socket could discard an oversized-request error when the request body had not been consumed. The server now reads a bounded amount before responding. Twelve repeated HTTP test suites passed after the fix.
- No physical microphone, speaker output, trained speech model, live LLM, real customer, telephone service or hosted CI run has been verified.

## Log format for dot

Append the stage, date, files changed, command and environment, tests passed/failed/skipped, evidence location, known limitations, a short explanation for Amar and next action. Do not include customer messages, audio, identifiers or secrets here.

### M0 re-verification on Amar's Windows laptop (2026-12-22)

- CPython 3.12.16, Node 24.12.0 and uv 0.13.12. 30 Python, 8 Node tests and 17 scripted turns passed. Running loopback HTTP guided flow confirmed only sat10 after the English, Tanglish and Tamil dialogue. No physical microphone or speaker test.
- Next: M1 typed API.

### M1 completed (2026-12-22)

- Added strict schemas, local-only configuration, session ownership, normalized errors, bounded request bodies, calls API and shared Desk state/replay adapter.
- Dependencies locked via uv; used base Uvicorn to keep the local install lightweight; WebSocket support enters M2.
- 12 focused API tests passed. Full regression: 42 Python tests, 5 subtests, 8 JavaScript tests, 17 scripted turns; one existing dependency warning.
- Live loopback HTTP test: fri10 proposed, sat10 replaced it, Tamil confirmation booked sat10 only, replay recovered same receipt and another session could not access the call.
- M1 is a temporary synthetic booking service with anonymous scoped sessions, not a hosted product. No audio, live LLM or real customer data.
- Test: uv run --locked python -m pytest tests/test_api.py tests/test_isolation.py -q.

### M2 completed (2026-12-22)

- Added 12-byte versioned PCM headers, 16k mono input, 24k output negotiation, bounded queues, per-connection epochs, duplicate/gap handling, disconnect cleanup, session-scoped WebSocket and explicit browser capture with windowed-sinc resampling. No audio persisted.
- Fixed initial test Host mismatch by passing real loopback host and cookie; origin/ownership checks stayed strict. 9 focused Python and 3 new JS tests passed. Full regression: 51 Python tests, 5 subtests, 11 JS tests, 17 scripted turns.
- Real loopback synthetic audio probe: 100 frames, 64,000 payload bytes and zero gaps. No speech model or physical microphone used, so this is transport evidence only.
- Test on a running API: uv run --locked python -m scripts.audio_probe --seconds 2 --sample-rate 16000.

### M3 adapter checkpoint (2026-12-22)

- Separate Python 3.12 faster-whisper CPU INT8 environment in progress. MIT tiny checkpoint pinned to d90ca5fe260221311c53c58e660288d3deb8d356. Bundled ONNX Silero VAD avoids PyTorch.
- Bounded child worker, 200ms pre-roll, ending silence detection, 12s limit, candidate-only transcript, Tamil/Tanglish normalization and WER/CER scorer.
- Six controlled tests passed, real ASR integration skipped (no real model result verified). No physical voice or audio recorded. Package downloads pending; retain typed fallback.

### M4 controlled checkpoint (2026-12-22)

- Local browser voice and optional eSpeak adapter, playback epochs, readback completion checks, stale callback and PCM discard, reviewed candidate entry. eSpeak not installed; actual audio timing and voice tests remain pending.
- Synthetic replay dropped three delayed frames and blocked stale confirmation; real authenticated socket readback/acknowledgement tests passed. Full current regression: 63 Python passed, 1 real-ASR test skipped, 5 subtests, 13 JS passed. No measured speaker or microphone latency.
- Run: uv run --locked python -m scripts.replay_interrupt --late-chunks 3.

### M5 controlled checkpoint (2026-12-22)

- Real LangGraph structure, typed intent and read-only tools implemented; deterministic policy guards exact confirmations inside Desk. Live Groq adapter requires dedicated credentials, explicit external permission and specified model. No external inference run.
- Network stalled on LangGraph/SQLite packages; optional agent extra locked, cached install stopped at missing langsmith wheel. Same node logic verified with local DirectAgent fallback. 6 new controlled tests passed, 2 graph tests skipped; replay and invalid candidate behavior verified.

### M6 completed (2026-12-22)

- Added additive SQLAlchemy identity/preference/review tables and Alembic migration 0001_identity; applied successfully. Verified fictional accounts only. Desk remains authoritative; atomic owned call binding, durable receipts, shared synthetic inventory, opt-in language preference and forget, staff ownership claims.
- Four M6 tests passed: customer isolation/remembrance, restart, contested ticket and pause. Full suite: 73 Python passed, 3 integration skipped, 5 subtests, 13 JS and 17 scripted turns.
- Test: uv run --locked python -m pytest tests/test_customers.py tests/test_restart.py tests/test_races.py tests/test_handoff.py -q.


### M7 completed (2026-12-22)

- React/Vite console, operator account sign-in, call overview, timeline, atomic claim/release, metrics and mobile layout. TypeScript build and two Chrome Playwright tests passed (desktop and mobile, fictional database).
- Seed 42 evaluation: 165/180 correct final outcomes, 55/60 per language; 15/15 unseen free-form cases failed; zero unauthorized confirmation events in this evaluation. No model generalization claim. Evidence: reports/metrics.json, quality.md, failures.md.
- Test: open the local dashboard on port 5179; or run uv run --locked python -m evaluation.run --seed 42.

### M8 local checkpoint (2026-12-22)

- Bounded redacted telemetry, session duration and frame limits, durable replay, optional PostgreSQL adapter and private deployment files. Docker not installed; container, PostgreSQL and multi-worker deployment not verified. Redis is optional only; speech worker container integration pending.
- 81 Python passed, 4 skipped, 5 subtests. Local concurrent synthetic control tests at 1, 2 and 5 callers; 5 callers, one booked and four rejected in 104.15 ms on this run (not audio or model latency). Lost-confirmation replay recovered original receipt. No raw speech or secret in tested telemetry.
- Test: uv run --locked python -m scripts.load_sessions --sessions 5 --seed 42 and uv run --locked python -m scripts.replay_failure.

### M5 follow-up (2026-12-22)
- LangGraph and SQLite checkpoint extras downloaded successfully on retry. Actual graph and guarded tool policy executed in local tests. Full graph-enabled suite: 83 passed, 2 skipped (real ASR and PostgreSQL), 5 subtests. Groq live inference remains disabled.

### M9 local release check (2026-12-22)
- Created release docs, CI workflow (not run on hosted GitHub), model card, demo plan, and one-command launcher. Fresh source copy with new uv environment installed from cache, M0 re-verified (30 unit tests, 8 JS and 17 turns), 81 base Python passed, 4 skipped, lint passed; npm ci offline and TypeScript/Vite build succeeded. Installed optional graph in fresh copy, fixed environment parsing for recording-off setting, then ran three Chrome tests (operator desktop/mobile and typed customer voice-lab login/booking) without recording or microphone. The original root graph-enabled suite has 83 passing tests, 2 skips and 5 subtests.
- To run: uv run --locked --extra agent python -m scripts.start_local. No real audio/LLM or container test claimed. No push or publication.


### Voice path follow-up (2026-12-22)
- Opt-in hands-free recognized phrases now run through the actual guarded LangGraph. The controlled socket test proves that a premature spoken yes cannot commit; after the matching readback acknowledgement, a new affirmative commits exactly once.
- A distinct optional Groq Whisper audio backend was added for low-memory systems. It needs a dedicated key, explicit external-audio startup flag and browser consent; frames are rejected before consent. Its mock transport was tested, no real audio sent.
- 87 graph-enabled Python tests passed, 2 skipped (actual local ASR, PostgreSQL), 5 subtests; 13 JS adapters passed and lint passed. Local speech dependencies still downloading slowly (actual speech inference/physical timing remain unverified).
- A three-language live LLM smoke runner is ready, awaiting a dedicated free key and permission for synthetic text requests. No live model metrics claimed yet.


### Local speech synthesis and evaluation preparation (2026-12-22)
- Speech dependency installation succeeded (faster-whisper CPU packages including CTranslate2, NumPy, ONNX Runtime and AV). The pinned multilingual model's large binary remained in download at this checkpoint.
- Official eSpeak NG 1.52.0 MSI was downloaded, its published SHA256 verified, and extracted project-locally under ignored var/tools (not installed system-wide). Real in-memory synthetic PCM generated English 64,326 bytes, Tamil 108,720 bytes, Tanglish with English pronunciation 107,726 bytes at 24 kHz. These prove actual synthesis output, not intelligibility or measured acoustic timing. Two actual TTS tests passed including PCM WebSocket cancellation; no microphone or speaker test.
- Two licensed public FLEURS validation examples (English and Tamil, CC BY 4.0) were fetched into ignored var/fleurs_eval for offline inference. Dataset audio float WAV was converted to 16-bit PCM. Tanglish synthetic eSpeak example ready separately; no human mixed-language recording yet. Commands: uv run --locked --extra agent python -m evaluation.fleurs --evaluate and uv run --locked --extra agent python -m evaluation.run_asr.


### Actual local Whisper model and smoke evaluation (2026-12-23)
- Resumed the pinned 75 MB model and loaded it successfully in the CPU INT8 worker. The silence test returned empty and uncertain. Full real-ASR/real-TTS graph-enabled test suite: 90 passed, 1 skipped (PostgreSQL), 5 subtests. The tests are not a voice-accuracy guarantee.
- Licensed FLEURS English clip WER 26.7%, CER 5.1%; Tamil clip WER 88.9%, CER 45.3%. One example per language, local inference elapsed 619.39 ms and 963.7 ms respectively. Synthetic eSpeak WER English 100%, Tamil 325%, Tanglish 80%; high error rates demonstrate weak recognition with tiny model and synthetic pronunciation. WER can exceed 100% because of insertions. The synthetic silence check passed. See reports/fleurs_smoke.json and asr_smoke_local.json for the observed transcripts and scores. No microphone, human mixed-language benchmark or acoustic round-trip latency.
- Added recognition language selection on the voice lab and summarized actual speech checks in the operator dashboard, rather than leaving ASR falsely unmeasured. Default reviewed transcripts remain safer; do not rely on hands-free mode for real customers. Dedicated external speech provider remains separately consent-gated.


### Live Groq intent smoke test (2026-12-23)
- Amar explicitly approved three free-tier synthetic booking requests. Configured openai/gpt-oss-20b ran with actual LangGraph and guarded booking policy. Two of three valid provider responses and two complete workflows passed (English and Tanglish). The Tamil request produced no valid intent, and no booking was written. No further provider requests made.
- Actual provider request times: English 1414.29 ms, Tamil 1691.50 ms, Tanglish 1325.59 ms. These are provider request times, not end-to-end voice latency. Evidence in reports/live_llm_smoke.json; very small sample, not a model accuracy benchmark.
- Live mode remains opt-in; launch with --live-llm only for authorized fictional conversations. Local offline speech/typed mode remains available. No real customer data, credentials in reports, recording, paid upgrade or publication.


### Voice flow and Tamil improvement (2026-12-23)
- Actual offline end-to-end synthetic conversation passed using the installed Windows voice to produce 16 kHz PCM, local Whisper Tiny, WebSocket, LangGraph, and actual eSpeak PCM replies. Saturday morning recognized in 441.22 ms; readback completed (182,400 bytes), then yes please recognized in 364.95 ms; only then sat10 booked and a 252,480-byte spoken acknowledgement was generated. No actual microphone or speaker playback measured. Report: reports/voice_e2e.json, rerun uv run --locked --extra agent python -m evaluation.voice_e2e.
- Compared beam 1, 3, 5 and explicit language hints on the five development clips, no additional downloads. For Tamil public clip, beam 1 88.9% WER, beams 3/5 100%. Hinting Tamil improved the synthetic Tamil clip from 225% to 100% WER on this separate experiment. Retained beam 1 and explicit language choice; no claim of generalization. Report: reports/local_asr_tuning.json.
- Amar approved three synthetic and two licensed public ASR comparisons via free Groq Whisper Large V3. FLEURS English WER 13.3% versus Tiny 26.7%, Tamil WER 55.6% versus 88.9%; Tamil CER 8.2% versus 45.3%. Synthetic English WER 50%, Tamil 275%, Tanglish 80% (unreliable synthetic pronunciations). One example per group, not a benchmark. Real public connector time was approximately 2.60s English and 5.15s Tamil; network included, not acoustic delay. Reports: reports/fleurs_smoke_cloud.json and reports/asr_smoke_cloud.json. No personal audio sent.
- Default remains offline; optional --cloud-speech now chooses tested Whisper Large V3 and requires browser consent before sending audio. A language mismatch in explicit English/Tamil mode marks a candidate uncertain. Reviewed confirmation remains default. Added comparative evidence and E2E status to the operator quality panel. GPT-OSS low reasoning and a slightly larger output cap were prepared and tested locally with mocks; live Tamil intent recheck not performed in this step.

### Service-center and streaming iteration (2026-12-23)
- Replaced fixed slots in an optional service-center profile with a rolling 30-day Asia/Kolkata calendar, service duration, opening hours, closure dates and two shared bays. Atomic overlap protection, expiring proposals, scoped availability and explicit confirmation prevent duplicate/unauthorized bookings. Legacy demo database remains separate.
- Actual LangGraph regression on 144 generated English/Tamil/Tanglish scheduling cases: 140/144 initially, then 144/144 after adding the missing Tamil cancellation phrase. Zero unauthorized mutations in this development set; not an independent held-out benchmark. Both reports retained.
- Added managed local accounts (salted scrypt passwords, login rate limits, token revocation), calendar UI and bounded per-stage p50/p95 telemetry. The real Chrome calendar fixture passed. Full local regression: 105 passed, 2 PostgreSQL integration skips, 5 subtests, lint passed.
- Actual local synthetic conversation at 15 dB added noise passed after fixing attached am/pm parsing. ASR 810.5/594.41 ms; synthetic receiver turn-to-first-playback p50 1009.14 ms and p95 3801.65 ms (two turns, not acoustic latency). Both before/after reports retained.
- An actual loopback LiveKit WebRTC room transported synthetic speech through the authenticated VoxPilot socket and returned 724,800 nonzero PCM bytes. Correct proposal generated, no booking confirmed. Report: reports/livekit_transport_smoke.json. This is a transport proof, not deployed SIP/telephone or browser WebRTC integration.
- Sarvam streaming STT and TTS adapters implemented and controlled tests passed; separate consent and provider key required. Live provider evidence tracked separately.
- PostgreSQL calendar adapter and Docker service profile prepared; Docker/PostgreSQL unavailable on laptop, integration tests still skipped. Physical microphone, real acoustic interruptions and production deployment remain unverified. No recording or publication.

### Actual Sarvam streaming verification (2026-12-23)
- Amar approved five synthetic/licensed sample clips and two fictional replies using free signup credits. All five actual streaming transcription requests returned results; both TTS replies returned nonzero PCM. No personal audio sent and no additional requests.
- Public Tamil FLEURS WER: local Whisper Tiny 88.9%, Groq Large V3 55.6%, Sarvam 38.9%; Tamil CER: 45.3%, 8.2%, 5.0%. Public English WER 13.3%, CER 2.6% on Sarvam (same as Groq). One clip each. Synthetic Tanglish WER 100%, worse than Groq 80%; no generalization claim. Synthetic Tamil WER 125%, English 50%. Recognition may confidently be wrong; retain reviewed transcript and explicit booking confirmation.
- Sarvam English first PCM 634.88 ms (188160 bytes); Tamil 512.25 ms (119040 bytes). First PCM network delay, not acoustic or complete turn latency. Speech-stream elapsed includes time feeding the audio clip. Report: reports/sarvam_smoke.json. Dashboard now displays Sarvam comparisons and TTS smoke.

### PostgreSQL and interruption follow-up (2026-12-23)
- Downloaded a checksum-verified 23 MB Zonky portable PostgreSQL 16.15 test bundle from Maven Central (test-only, no permanent Windows service). Ran three fresh password-protected databases on an ephemeral loopback port with 32 MB shared buffers.
- All three real PostgreSQL integration tests passed: contested legacy slot, overlapping rolling-calendar capacity, and actual migration/managed-auth/API booking/replay/restart/preferences/customer isolation/escalation/operator logout. Both test servers stopped cleanly.
- Full local graph, speech, deployment and media regression: 108 passed, zero skipped, 5 subtests passed in 20.56 seconds. Evidence: reports/postgres_smoke.json. Re-run using scripts/verify_postgres.ps1 -Full.
- Actual local eSpeak PCM interrupted by synthetic "yes please" recognized by Whisper. No booking; premature confirmation required review, old acknowledgement rejected, no stale PCM received during input, original proposal retained. Synthetic fast input-to-cancel 5.47 ms (not acoustic or real human latency). Report: reports/voice_interrupt_smoke.json. Re-run using uv run --locked --extra agent python -m evaluation.voice_interrupt_smoke.
- Managed PostgreSQL accounts can now be provisioned with scripts.accounts --postgres. Compose keeps recording and external providers off. PostgreSQL and Docker smoke CI jobs configured locally, YAML parsed and loopback/private network constraints checked. Docker/Podman not present on Windows or existing Ubuntu WSL; actual container build and hosted CI not executed. No publishing or microphone recording.

### Production hardening (2026-12-23)
- Docker Engine 29.10.2 and Compose 5.8.1 installed in existing Ubuntu 22.04 WSL2 via Docker's signed apt repository, no Docker Desktop or Windows startup changes. Local API and console images built. Official PostgreSQL image download underway at this checkpoint.
- Container npm audit identified critical Vite 7.3.0 advisories. Updated to the compatible fixed 7.3.8 release and locked dependencies. Actual repeat npm audit reported zero known vulnerabilities; TypeScript/Vite build passed. This is not an independent security audit.
- Added circuit breaker (three consecutive model failures, 30-second cooldown, one recovery probe) and bulkhead (two concurrent provider requests; no automatic paid retries). Independent call locks avoid head-of-line blocking across unrelated calls. Controlled mock failure/recovery and concurrency tests passed.
- Added real database readiness endpoint (/ready) with 503 on database failure, separate from liveness, Compose readiness dependency, bounded PostgreSQL pool/connect timeouts, security response headers, and authenticated redacted operational counts and circuit status.
- Revoked active voice sessions are rejected at the next control message, periodic PCM authorization check, or final recognition before applying a turn. Secret-file based managed deployment and separate opt-in Sarvam and Groq egress overlays validated with Compose config. No external audio or inference invoked for this development step.
- Rolling availability uses one indexed occupancy read after identity lookup, two SQL queries per populated day. Actual local contended calendar load: 1, 5 and 20 callers, at most two accepted bookings and exact replay for every caller. In the 20-case run all 18 excess confirmations were denied, p50 67.10 ms, p95 555.54 ms, total 669.02 ms. Synthetic local text/control only, not voice or a production load SLA. reports/calendar_load.json.
- Complete native regression after changes: 116 passed, zero skipped, 5 subtests, 22.93 s, actual PostgreSQL and local ASR included. Both disposable database servers stopped after tests. Report reports/production_reliability.json. No physical microphone or publishing.

### Managed Docker runtime verification (2026-12-23)
- Built the API and patched console images and pulled PostgreSQL 16 Alpine. Initial HTTP proxy check failed because the internal-only network did not publish the port. Added a separate ingress network only to the console; database and API remain on the private network.
- Actual Docker Engine 29.10.2 / Compose 5.8.1 managed loopback smoke passed: database readiness, health, console, audio page, managed login, unauthenticated rejection, booking proposal and confirmation, exact replay, operator metrics, and database restart recovery. Report: reports/container_smoke.json. Isolated test containers and volume removed afterward. No external providers, recordings or real appointments.
- Full native regression remains 116 passed, zero skips, five subtests. Real microphone/acoustic interruption, representative speech evaluation, TLS/identity federation and real telephony deployment remain unverified. Hosted CI not run or published.

### Customer experience redesign (2026-12-23)
- Replaced the developer-style voice lab with a responsive customer call screen: animated assistant, clear language picker, one-click fictional demo sign-in, start/end call and explicit microphone consent, separate proposed/confirmed booking cards, readable IST appointment times and editable typed fallback. Advanced voice/packet controls and calendar browsing are collapsed by default. Managed accounts still require their password; the temporary profile needs no account.
- Launcher now opens the customer interface by default; operator console links back to the customer page. No speech/provider calls or device microphone used by these changes.
- Actual headless Chrome regression on an isolated loopback database passed at desktop 1366 and mobile 390px: automatic demo login, language, connection, service calendar, proposal distinct from confirmed state, confirmation with readable time, disconnect, no viewport overflow or page errors. qa/voice_ui.cjs; screenshots in ignored var/. Frontend TypeScript/Vite build passed, scoped lint passed, 13 Node audio/voice tests passed. Native regression 110 passed, 6 optional integration/model skips, 5 subtests passed in 22.55s. Earlier all-enabled 116-test run and Docker results are historical, not rerun for this UI change. Physical microphone testing remains pending.

### Live voice usability and reliability repair (2026-12-23)
- User reported speaking after starting a call did not produce a transcript or appointment and the voice sounded poor. Identified separate hidden microphone activation and silent Sarvam-to-eSpeak/browser downgrade before consent or provider failure. Voice-call click now initiates capture after consent/connection; separate text-only option, microphone level, active mic label, recognition/review feedback, voice-provider identity and transport reset recovery. No automatic provider substitution in Sarvam mode; explicit text fallback instead.
- Added 120 ms starting/rebuffer jitter buffer and drift-corrected bounded PCM pacing, preserving playback epoch cancellation. Actual headless Chrome used a generated fictional WAV with fake microphone (no physical recording), real capture worklet, WebSocket, local ASR and service calendar; proposal card changed from speech alone, confirmed booking remained empty. Mocked Sarvam success/failure/consent tests verified provider metadata and no silent fallback; no new live API requests. Real Sarvam voice quality and user microphone need user retest.
- Scoped lint passed; 14 Node tests passed; 118 Python tests, zero skips, five subtests in 25.48 s with isolated PostgreSQL and real local ASR/TTS flags enabled, temporary DB server stopped. Report reports/voice_input_repair.json.

### Professional voice visualization and first-time guide (2026-12-23)
- Replaced cartoon avatar with a professional microphone and 25-bar signal display. Bars react to measured microphone RMS and assistant PCM amplitude; idle is flat, no simulated speech effect. Green voice/confirmation actions, red end/cancel actions, blue text/send and amber availability lookup; accessible contrast, labels and reduced-motion support.
- New visitor dialog offers a six-step guide or returning-user skip; covers language, consent, call/mic controls, transcript, appointments, availability, accounts, troubleshooting and dashboard. Saves only a browser-local seen flag; guide can always be reopened and never starts a call.
- Actual offline Chrome browser tests passed: new-user tour including back/next, returning-user skip, reload and reopening, desktop/mobile and complete typed booking flow. Fake microphone with locally synthesized speech passed through actual browser capture and local ASR: waveform recorded 12 nonzero level changes and speech created a proposal; no real microphone, provider usage or booking confirmation. All 14 Node audio tests passed. Backend unchanged; the previous all-enabled 118-test Python result remains historical.

### Ephemeral speech replay, DSP quality & observability (2026-12-23)
- Added RAM-only utterance replay (`voxpilot/web/replay.mjs`) with valid 16 kHz RIFF/WAVE encoding, 240 ms pre-roll ring buffer synced to `speech.start`/`speech.end`, 32-bar waveform playback cursor, duration/dBFS/SNR/confidence/latency badges, bounded 5-clip history, Clear button, and optional headphone-safe live mic monitor (off by default). No disk recording or external upload.
- Added pure-Python audio quality analyzer (`voxpilot/audio/quality.py`) and bounded adaptive EMA noise-floor tracking inside `voxpilot/audio/segmenter.py`; warnings attach to `transcript.final` and Prometheus metrics.
- Added zero-dependency Prometheus `/metrics` (`voxpilot/operations/metrics.py`), W3C `traceparent` distributed tracing (`voxpilot/operations/tracing.py` + `GET /v1/operator/traces`), LRU-bounded Token Bucket rate limiting (`voxpilot/operations/ratelimit.py`, keyed by client host on call creation and by session on turns), and operator SSE live event bus (`voxpilot/operations/events.py` + `GET /v1/operator/events`).
- Updated `console/src/api/types.ts`, `console/src/pages/Quality.tsx`, `console/vite.config.ts`, `docs/architecture.md`, `docs/api.md`, `docs/privacy.md`, and `README.md`.
- Verified: M0 (`30` Python, `8` Node, `17` turns), `17/17` Node QA tests (including 3 new `qa/replay.test.mjs`), Ruff `All checks passed`, console `tsc --noEmit && vite build` clean in `1.29s`, `11/11` new Python tests (`test_audio_quality.py`, `test_observability.py`) passing, live loopback `/metrics` (`200`) + W3C `traceparent` header confirmed, and headless Chrome `qa/voice_ui.cjs` passed at 1366px and 390px (no physical microphone or cloud provider used). Full pytest before fixing the anonymous-host rate-limit key bug was `122 passed, 1 failed, 3 skipped`; physical microphone replay and listening test remain pending Amar's live run.
- Key idea taught: Keying `POST /v1/calls` rate limiting on a session cookie fails against unauthenticated clients because each call issues a fresh cookie; key session-creation endpoints on client identity and authenticated mutation endpoints on session identity.
- Next task for Amar: Start the app with `uv run --locked --extra agent python -m scripts.start_local --service-calendar --local-speech --espeak`, speak one real turn, click **Play my speech** to verify audio clarity/SNR, and check `http://127.0.0.1:8012/metrics`.
