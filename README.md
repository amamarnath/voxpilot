# VoxPilot

**A multilingual bike-service receptionist for an AI engineering portfolio.** The local project now includes a persistent API, streaming audio transport, consented preference memory, an operator console and reproducible synthetic evaluation. Actual ASR/voice and live LLM checks are pending; see PROGRESS.md.

[Build plan for dot](VoxPilot_Roadmap.md) · [Current checkpoint](PROGRESS.md) · [Working instructions](AGENTS.md)

## Run the starter

Open the folder containing `pyproject.toml` in VS Code. Run these commands in PowerShell with uv and an installed Python 3.11 to 3.14. Node.js 20 or newer is used for the eight voice adapter tests. No API key, model download, database server or microphone is required for the guided demo.

```powershell
uv run --locked python -m scripts.verify --require-node
uv run --locked python -m voxpilot serve
```

Open [the local simulator](http://127.0.0.1:8765/) in Chrome. Leave the terminal open. Press Ctrl+C to stop. If the address is occupied, use `uv run --locked python -m voxpilot serve --port 8766` and open the printed address.

### Try a three-turn conversation

Use the purple example button three times. Each step also works as typed text.

| Step | What you send | What should happen |
| --- | --- | --- |
| 1 | Book a bike service for Friday at 10 AM. | Friday appears under Proposed. Confirmed is empty. |
| 2 | Wait, Saturday morning ku change pannunga. | The proposal changes to Saturday at 10 AM. Friday stays unbooked. |
| 3 | சரி | Only Saturday is confirmed. The assistant responds in Tamil. |

Now select Friday at 3 PM and choose Decline. Saturday stays confirmed. Select Request cancellation and confirm to release it. Ask for staff pauses the simulator. New call starts a fresh fictional shop.

**Voice controls.** Read reply uses a compatible local system voice. Tanglish uses an English voice, so pronunciation varies. The microphone checks for on-device dictation in the chosen language. If supported, it creates a draft that you review and send. A missing voice or language pack leaves typing and the time buttons available. The app does not automatically install speech packs or choose a cloud speech service.

### Terminal alternatives

```powershell
uv run --locked python -m voxpilot demo
uv run --locked python -m voxpilot chat
```

The first command verifies four conversations. The second accepts phrases such as `Friday morning`, `Saturday 3 PM`, `yes`, `no`, `cancel` and `staff`. Enter `/quit` to exit. See [dialogues](examples/dialogues.json) for accepted examples. Without Node you can run `uv run --locked python -m scripts.verify`. It explicitly reports skipped voice tests if Node is absent.

### What works today

- A rule-based phrase list recognizes selected English, Tamil and Tanglish inputs. The two simulated dates are 8 and 9 January 2027 in India. Each morning or afternoon has exactly one demo time.
- A proposal expires after 120 seconds. A correction invalidates the earlier confirmation. SQLite enforces one reservation per shop and time. Failed moves keep the original reservation.
- The loopback-only app uses a temporary database. A new call has isolated slots. The race test intentionally shares one shop across callers. Recorded state disappears after a normal server shutdown.
- The server retains synthetic outcomes and request fingerprints for replay within the simulation. Enter only fictional data. There is no real service appointment, outbound call, staff notification or payment.

The starter uses a limited vocabulary. It does not yet provide a trained conversational model, continuous microphone streaming, acoustic interruption detection or a live transfer. See the roadmap for those milestones.

### Optional browser regression

With Playwright for Node and its Chromium runtime installed, start the server, then run `node qa/browser.cjs` in another terminal. It exercises the interface at widths 1366 and 390 without requesting a microphone. Local screenshots go to ignored `var/screens/`. The regular verification command requires no Playwright install.

## M1: local typed API

The M0 simulator is unchanged. Start the separate API with `uv run --locked uvicorn voxpilot.api.app:app --host 127.0.0.1 --port 8012 --no-access-log`. Use the synthetic examples and the cookie-preserving PowerShell requests in the roadmap. The service stays on loopback; no account, recording or external provider is required.

## M2: local audio transport

Run `uv run --locked uvicorn voxpilot.api.app:app --host 127.0.0.1 --port 8012 --ws-max-size 4096 --ws-max-queue 25 --no-access-log`, then `uv run --locked python -m scripts.audio_probe --seconds 2 --sample-rate 16000`. Browser transport controls: http://127.0.0.1:8012/audio-demo. The microphone is off until explicitly started; the transport does not yet recognize speech.

## M3/M4: voice lab (controlled checkpoint)

Local model dependencies live in `speech/`; see its README for the pinned public model and CPU setup. Start the API with `$env:VOXPILOT_STT='local'` only after the model check succeeds. Speech produces reviewed candidate text, not a booking. `http://127.0.0.1:8012/audio-demo` has explicit mic and local readback controls. Physical audio/model accuracy remains unverified.

## Persistent fictional profile and optional graph

Start local durable profile: `uv run --locked alembic upgrade head`, then `$env:VOXPILOT_PROFILE='persistent'` and run the API command above. Demo accounts: customer-a / demo-a-2468, customer-b / demo-b-8642, operator-a / demo-ops-1357, operator-b / demo-ops-9753. These are synthetic access codes only; never use real details. For LangGraph, install `uv sync --locked --extra agent` when the network is stable. Base mode falls back to controlled rules if the graph extra is absent.


## Run the expanded local project (recommended)

From the VoxPilot root in VS Code PowerShell:

```powershell
uv sync --locked --extra agent
Set-Location console
npm.cmd ci
Set-Location ..
uv run --locked --extra agent python -m scripts.start_local
```

The launcher opens the customer voice assistant at http://127.0.0.1:8012/audio-demo. The operator console is linked in its header at http://127.0.0.1:5179/ (operator-a / demo-ops-1357). This uses a fictional account and persistent SQLite. The audio laboratory is http://127.0.0.1:8012/audio-demo; sign in with a fictional customer first in persistent mode. Do not capture actual audio without permission. The standalone guided customer simulator remains `uv run --locked python -m voxpilot serve` at http://127.0.0.1:8765/. Stop your own server with Ctrl+C.

```powershell
uv run --locked python -m scripts.verify --require-node
uv run --locked python -m pytest -q
uv run --locked ruff check voxpilot tests scripts evaluation
node --test qa/*.test.mjs
uv run --locked python -m evaluation.run --seed 42
uv run --locked python -m scripts.load_sessions --sessions 5 --seed 42
uv run --locked python -m scripts.replay_failure
```

Reported synthetic text outcome: 165/180, all 15 unseen free-form stress cases failed, no unauthorized mutation within that test. These are not ASR or LLM scores. The LangGraph extra is now installed and verified on the laptop. Real speech and live provider require separate checks; The managed Docker/PostgreSQL loopback smoke passed; public deployment remains unverified. See docs/architecture.md, docs/api.md, docs/privacy.md, docs/runbook.md and reports/model_card.md.


### Optional live LLM and local speech
For a dedicated Groq key (only with authorized external use), create the ignored root .env file and set VOXPILOT_LLM_KEY and VOXPILOT_LLM_MODEL. Do not paste credentials into chat or source code. The default launcher never sends messages to a model. The explicit --live-llm flag enables Groq on configured fictional inputs; usage may be subject to provider limits or charges. Test the model only when approved.
After the pinned local model passes speech/worker.py --check-model, add --local-speech to the launcher. This connects the local worker, but the microphone is still off until you press Start microphone. No recording is stored.


The voice lab includes an optional hands-free setting. Only recognized known phrases run automatically; uncertain or unknown recognition remains an editable draft. A spoken confirmation must follow the completed readback of the same current proposal.
For a separately approved cloud speech alternative, the launcher accepts --cloud-speech (never combine it with --local-speech). Groq Whisper receives transient audio only after the visitor explicitly checks the consent box; this mode is disabled by default. No local recordings are retained. Actual provider requests and physical voice quality remain unverified unless noted in PROGRESS.md.

Local eSpeak NG 1.52.0 is available on the laptop in the ignored var/tools directory. Use --espeak for its real English/Tamil PCM output (Tanglish uses English pronunciation). Combine --espeak --local-speech only after the model check succeeds. Actual waveform and cancellation were verified; no listening or physical latency claim.

The pinned local Whisper model is now downloaded and verified on this laptop. Run with --local-speech --espeak to test the voice path. Speech error rates on very small samples were high, especially Tamil and Tanglish. Use the editable transcript and explicit confirmation; do not present it as reliable production speech. Actual evidence appears in the dashboard and reports/fleurs_smoke.json, reports/asr_smoke_local.json.

Live Groq smoke evaluation: openai/gpt-oss-20b passed 2/3 fictional booking workflows (English and Tanglish), Tamil failed safely. Details: reports/live_llm_smoke.json and the operator quality panel. This is not a production accuracy benchmark.

### Actual spoken simulation and Tamil comparison
A real synthetic English spoken conversation passed end-to-end: proposal, PCM readback, spoken yes, guarded booking, PCM acknowledgement. Re-run uv run --locked --extra agent python -m evaluation.voice_e2e on Windows (no microphone/audio playback). The local model and Groq Whisper Large V3 were compared on one public English and one public Tamil clip plus three synthetic samples. The public Tamil character error rate improved from 45.3% to 8.2% with the cloud model; the sample is too small for a production claim and synthetic mixed speech remains weak. Prefer the Tamil language hint for pure Tamil. Optional --cloud-speech uses the tested large-v3 model, with explicit browser consent and provider account limits. Default remains local, no recording.

### Upgraded service-center demo

Run from the project root (PowerShell):

```powershell
uv run --locked --extra agent python -m scripts.start_local --service-calendar --local-speech --espeak
```

The rolling calendar uses fictional bike-service appointments, two bays and configurable opening hours/services in fixtures/service_center.json. It has its own database under var/. Open http://127.0.0.1:8012/audio-demo or the operator console at http://127.0.0.1:5179/. The original demo remains available without --service-calendar.

For optional Sarvam streaming speech, add VOXPILOT_SARVAM_KEY to the private root .env and choose --sarvam-speech instead of --local-speech --espeak. Explicit browser consent is required for external speech; use only fictional conversations and approved provider credits.

For managed local authentication, provision accounts in a separate database using hidden password prompts:

```powershell
uv run --locked --extra agent python -m scripts.accounts create owner --role operator
uv run --locked --extra agent python -m scripts.accounts create customer --role customer
uv run --locked --extra agent python -m scripts.start_local --service-calendar --managed-auth --local-speech --espeak
```

The 144-case multilingual calendar development regression, actual noisy synthetic voice flow and actual local WebRTC transport proof are documented in PROGRESS.md and reports/. The media extra provides the experimental LiveKit bridge, not telephone or production deployment. PostgreSQL container validation passed; real microphone/interruptions remain pending.

### Verified PostgreSQL deployment checks

On this Windows laptop the private, ignored test-only PostgreSQL 16.15 bundle is available. Run the isolated verification without installing a database service:

```powershell
.\scripts\verify_postgres.ps1 -Full
```

This starts a password-protected loopback test server, creates three fresh fictional databases, runs the regression and stops the server. For database-only tests omit -Full. The updated report records 116 passing tests and no skips. The PostgreSQL and Docker checks are configured in the local CI workflow, and the managed container test passed locally (hosted CI not run).

A real synthetic interruption test can be run with:
```powershell
uv run --locked --extra agent python -m evaluation.voice_interrupt_smoke
```
No microphone is involved; this verifies interruption and confirmation safety, not acoustic latency.

### Production-style container profiles

Docker Engine and Compose are installed in Ubuntu WSL2 on this laptop. Use the offline demo configuration for local synthetic demonstrations. It has real liveness (/health) and database readiness (/ready). For a managed deployment, use compose.managed.yaml with a private password file readable by application UID 10001 and protected against other users. Separate compose.sarvam.yaml and compose.llm.yaml overlays explicitly enable opt-in provider egress and credentials mounted from private files. The database remains on the private network. Do not enable providers or supply real customer data without authorization. There is no TLS, real identity federation, telephone carrier or production SLA claim.

```powershell
uv run --locked --extra agent python -m scripts.calendar_load
```

This exercises 1, 5 and 20 fictional callers competing for two bays and verifies exact receipt replay. Results are recorded in reports/calendar_load.json. The operator quality page includes measured operational outcomes.

### Verified managed Docker smoke
From this laptop's PowerShell, with Docker running in Ubuntu WSL2 and the test images already built:

```powershell
wsl -d Ubuntu-22.04 -u root -- bash /mnt/c/Users/premt/OneDrive/Desktop/VoxPilot/scripts/verify_container.sh
```

This uses disposable fictional accounts and a temporary database. Actual HTTP login, confirmed booking, duplicate-request replay, dashboard/metrics, and restart persistence all passed. The test cleans its own stack and volume. See reports/container_smoke.json. Only the console has a loopback published port via its separate ingress network; the base API and database stay isolated. This is local deployment verification, not a production certification.

### Customer voice assistant
Choose the language, accept the displayed consent for provider-enabled speech, and click Start voice call (the fictional demo account signs in automatically). Allow Chrome microphone access; the mic level and Mic on label show capture. Use text instead is a separate option. Sarvam mode never silently substitutes the local robotic voice; if unavailable, the written answer remains visible. Confirm only the proposed time you want. You can browse times or type instead; end the call whenever you want. In managed mode, sign in using a provisioned account. The operator dashboard is a separate staff interface, linked in the header.

The browser smoke qa/voice_ui.cjs must point VP_UI_ORIGIN at a fresh offline persistent service-calendar fixture. It exercises a booking on synthetic data at desktop and mobile widths, never requests microphone access or sends external speech.

First visit to the customer assistant offers a six-step quick tour or returning-user skip. Page guide reopens it. The waveform reflects actual microphone/PCM levels, and action colors distinguish call/confirm (green), text/send (blue), availability (amber) and end/cancel (red).

### Speech replay, DSP diagnostics & observability

- **Hear what you said (RAM-only replay)**: Every captured voice turn appears with a **Play my speech** button, 32-bar utterance waveform scrubber, duration, loudness (`dBFS`), SNR, language, ASR confidence, and latency badges, plus a collapsible list of the last 5 turns in browser RAM. Clear wipes them immediately; nothing is saved to disk or uploaded.
- **Headphone-safe live mic monitor**: Optional checkbox inside *Voice & troubleshooting settings* (strictly off by default to prevent echo).
- **Audio DSP & adaptive VAD**: Pure-Python analyzer (`voxpilot/audio/quality.py`) tracks an adaptive noise floor and flags `too_quiet`, `clipped`, `high_noise`, and `very_short` audio before blaming speech recognition.
- **Production observability**:
  - `GET /metrics` — Prometheus exposition (`0.0.4`) with bounded counters, gauges, and latency histograms.
  - W3C `traceparent` header propagation and `GET /v1/operator/traces` redacted span inspection.
  - `GET /v1/operator/events` — Operator-authenticated Server-Sent Events (SSE) live feed.
  - Per-client / per-session Token Bucket rate limiting (`429 RATE_LIMITED` with `Retry-After`).

```powershell
# Run the expanded test suite (Python + 17 Node audio/replay tests + Ruff)
uv run --locked ruff check voxpilot tests scripts evaluation
node --test qa/*.test.mjs
uv run --locked --extra agent python -m pytest tests/test_audio_quality.py tests/test_observability.py -q
```
