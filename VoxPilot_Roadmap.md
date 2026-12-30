# VoxPilot | Multilingual voice agent

**Implementation roadmap for dot · Project 2 · Windows, VS Code, uv and 8 GB RAM**

[Start here](#start-here) · [Milestones](#delivery-plan) · [Tools](#tool-choices) · [File map](#files-in-the-starter) · [Build steps](#build-instructions) · [API and data](#action-policy) · [Tests](#test-matrix) · [Evaluation](#evaluation) · [Portfolio demo](#portfolio-walkthrough) · [Final checks](#definition-of-done)

## Start here

Build a bike-service receptionist that can follow a change from English to Tanglish to Tamil, stop an outdated reply and reserve exactly one appointment after confirmation. A visitor should be able to see which time the assistant is proposing and which time it actually booked.

### Handoff to dot

1. Extract the supplied ZIP once in a fresh location. The archive already has a top-level `VoxPilot` directory. Open the folder containing `pyproject.toml` in VS Code. Preserve existing work and keep this project separate from DocuMind and the portfolio website.
2. Read `AGENTS.md`, `README.md`, `PROGRESS.md` and this roadmap. Verify the supplied M0 simulator. Your first implementation task is **M1**, the typed FastAPI booking service. If the starter is missing, see [Rebuild M0](#rebuild-m0).
3. Implement M1 through M9 sequentially. Create the listed files as needed. Run each milestone’s checks, fix regressions and record the results in `PROGRESS.md`. Explain one design decision and give Amar a command to try. Continue available local work when a device or provider is unavailable.
4. Use free local tools first. Ask before paid services, recording, using the microphone, sending private data, external calls, pushing changes or publishing. Keep credentials out of code. Use a fictional booking system throughout the demo.

### Verify the starting project

Run the following commands in PowerShell from the project root.

```powershell
uv --version
uv python list --only-installed
node --version
uv run --locked python -m scripts.verify --require-node
uv run --locked python -m voxpilot demo
uv run --locked python -m voxpilot serve
```

Expect 30 Python checks, 8 JavaScript checks and 17 checked turns across 4 scripted conversations. Node.js 20 or newer runs the JavaScript checks. Open [the local simulator](http://127.0.0.1:8765/) in Chrome. Press Ctrl+C in its terminal to stop. If the port is busy, select another with `--port 8766`. No personal details, system-wide installation changes, LLM key or GPU are needed for this stage.

If Python and uv disagree about installed versions, prefer the interpreter that `uv python list --only-installed` can run. Do not change the system Python or delete another project's environment.

### The demonstration to build around

A customer wants a service appointment. They change languages and correct themselves while the assistant is speaking. The final system should stop speaking promptly, keep the latest request and commit exactly one appointment after a fresh confirmation.

| Turn | Customer says | What the system does | Confirmed appointment |
| --- | --- | --- | --- |
| 1 | “Book a bike service for Friday at 10 AM.” | Checks Friday, proposes the slot and asks for confirmation | None |
| 2 | “Wait, Saturday morning ku change pannunga.” | Stops any obsolete reply, replaces Friday with Saturday and asks again | None |
| 3 | “சரி” (“Okay”) | Validates a fresh affirmative for the current question, then books Saturday | Saturday at 10 AM |
| 4 | “Move to Friday 3 PM.” | Offers a move while retaining Saturday | Saturday at 10 AM |
| 5 | “No.” | Discards only the proposed move | Saturday at 10 AM |

**Why this scenario matters.** A customer correction may arrive while audio, tool calls and database updates are in flight. The demo should show both what the assistant said and what the scheduling system actually saved. If the two disagree, treat the receipt in the database as authoritative and correct the spoken response.

### Scope and evidence

- **Included M0.** A local web page, a CLI, SQLite, a finite multilingual phrase grammar, booking, rescheduling, cancellation, simulated staff pause and a decision log. Optional controls use compatible local browser voices and dictation packs. Dictation produces a draft. The user explicitly sends it.

- **Still to build.** Continuous microphone streaming, speech recognition with real model inference, audio interruption detection, an LLM agent, durable customer memory, an operator inbox, load testing and deployment. A browser speech callback test cannot establish microphone quality or voice latency.

- **Business scope.** One fictional bike-service shop. M0 uses Friday 8 January and Saturday 9 January 2027 in India, at 10 AM and 3 PM. One active appointment per caller. Every fresh browser call is an isolated simulation. The concurrency test explicitly shares a shop across callers.

- **Operating boundary.** The public demo, if approved, uses synthetic data. A real phone number, SMS provider, calendar write or live customer is outside this initial release. Never silently convert a demo into a real appointment system. A staff transfer is pending until a staff member accepts it.

### How a live turn should work

This is the target for M2–M6. M0 starts with typed text or a reviewed dictation draft. M0 uses its small phrase list in place of the future speech model and agent.

```mermaid
flowchart TD
    A["Caller audio"] --> B["Speech detection and transcription"]
    B --> C{"Complete utterance?"}
    C -->|No| D["Wait or ask for clarification"]
    C -->|Yes| E["Agent proposes an intent"]
    E --> F{"Current proposal confirmed?"}
    F -->|No| G["Check available times and ask"]
    F -->|Yes| H["Validate ownership, expiry and availability"]
    H --> I{"Booking transaction"}
    I -->|Success| J["Read back the receipt"]
    I -->|Conflict| G
    G --> K["Speak the latest reply"]
    J --> K
    K --> L{"Interrupted?"}
    L -->|Yes| M["Flush old audio and listen again"]
    M --> B
    L -->|No| N["Wait for the next turn"]
```

A playback interruption stops audio. It cannot cancel an appointment. Any change to a saved reservation requires a fresh confirmation.

## Delivery plan

Treat the session counts as planning estimates. The checks in each section decide whether a milestone is ready.

| Stage | Result | Suggested sessions | Evidence |
| --- | --- | --- | --- |
| M0 | Working browser and terminal simulator | Included | Clean extraction, regression tests and guided scenario |
| M1 | Typed REST API and scoped sessions | 2–3 | Same state transitions over HTTP, tested isolation |
| M2 | Real audio transport and replay | 3–4 | Verified PCM frames and cancellation with no microphone required in CI |
| M3 | Multilingual speech-to-text | 3–5 | Local model run, error analysis by language and safe uncertainty handling |
| M4 | Speech playback and interruption | 3–5 | First complete spoken turn, measured cut-off delay, no stale audio |
| M5 | LangGraph agent and booking tools | 3–5 | Constrained intents, confirmations and retry-safe actions |
| M6 | Persistence, scoped memory and staff review | 3–5 | Restart, consent, forgetting and operator takeover |
| M7 | Operator dashboard and evaluation | 3–4 | Inspectable traces, reproducible metrics and failures |
| M8 | Hardening and deployment profile | 3–5 | Reconnect, race, load and privacy evidence |
| M9 | Portfolio release | 2–3 | Fresh-install guide, short video and measured claims |

Keep a usable demonstration at M0, M4 and M7. Learn the purpose of each boundary as it is added. Defer optional infrastructure if it makes the core voice turn harder to reproduce.

## Tool choices

| Component | Primary tool | Decision |
| --- | --- | --- |
| Environment | Windows PowerShell, VS Code, Git, uv | One lockfile per Python environment, no manual activation required |
| M0 | Python standard library, SQLite, HTML, CSS and JavaScript | Fast first run, local fake shop, explicit state transitions |
| API | FastAPI, Pydantic v2, Uvicorn, HTTPX | Strict typed boundaries and in-process tests |
| Live audio | Web Audio API, AudioWorklet, WebSockets, asyncio | Control sample rate, queue depth and cancellation. Start with one browser and one worker. |
| Turn detection | Silero VAD, initially via a separate speech environment | Voice activity detection identifies speech boundaries. Use buffering to satisfy the model's actual frame requirements. |
| Recognition | faster-whisper, multilingual tiny or base, CPU INT8 | Start with short utterances. Test Tamil, English and mixed speech separately. |
| Speech output | Local browser voice in M0, eSpeak NG as a local PCM baseline in M4 | Check installed English and Tamil voices. Evaluate pronunciation before selecting a showcase voice. |
| Agent | LangGraph, typed tools, provider-neutral LLM adapter | Follow the existing booking policy. Keep routing and confirmation testable without LLM inference. |
| Database | SQLite locally, SQLAlchemy, Alembic and PostgreSQL in the multi-worker profile | Put correctness in transactions and constraints. Redis can hold transient work and session notifications. |
| Operator UI | React, TypeScript, Vite, Playwright | Add a monitoring and review console while retaining the light M0 interface |
| Observability | Structured event logs, OpenTelemetry, optional self-hosted Langfuse | Record timing, state and tool outcomes. Exclude raw speech and sensitive tool arguments by default. |
| Quality | unittest, Node test runner, pytest, Ruff, Playwright, GitHub Actions | Unit, transport, integration, browser and release checks |
| Deployment | Docker Compose, optional LiveKit/WebRTC comparison | Keep the WebSocket path as the reproducible reference. Test WebRTC only for a defined network or media requirement. |

**Hardware guidance.** Use one recognition model and one audio session initially. Begin with multilingual `tiny` and compare `base` on the same material. Use a separate Python 3.12 CPU environment if speech wheels conflict with the working interpreter. Avoid a large local LLM, multiple recognition workers and the full monitoring stack running together. Record peak RAM and response time before expanding. Keep the existing demo usable during downloads or provider outages.

## Files in the starter

All paths are relative to `VoxPilot/`. Later tables use filenames relative to the directory shown in the same row. Add `__init__.py` to new Python packages. Create working code and tests as each milestone begins.

| Path | Responsibility |
| --- | --- |
| `README.md`, `AGENTS.md`, `PROGRESS.md` | How to run, instructions for dot and current checkpoint |
| `VoxPilot_Roadmap.md` | This implementation plan |
| `pyproject.toml`, `uv.lock`, `.gitignore`, `.env.example` | Environment, locked package metadata, exclusions and future local defaults. M0 ignores environment files. |
| `voxpilot/__init__.py`, `voxpilot/__main__.py` | Entry point for `demo`, `chat` and `serve` |
| `voxpilot/language.py` | Phrase matching, supported local dates, response templates and language selection |
| `voxpilot/desk.py` | SQLite transaction, pending proposal, expiry, revision checking, receipt replay and booking constraints |
| `voxpilot/server.py` | Loopback-only M0 server. Keep it private. |
| `voxpilot/web/index.html`, `app.css`, `app.mjs` | Conversation, time buttons, guided example, decision log and retry behavior |
| `voxpilot/web/voice.mjs` | On-device dictation gating, playback and invalidation of late callbacks |
| `examples/dialogues.json` | Four example conversations. Each row carries input, expected outcome, confirmed slot, pending change and language. |
| `scripts/verify.py`, `tests/test_desk.py`, `tests/test_server.py` | Baseline checks, concurrent bookings and HTTP contracts |
| `qa/voice.test.mjs`, `qa/browser.cjs` | Controlled browser speech tests and an optional real Chromium workflow |
| `.github/workflows/checks.yml` | Starter CI configuration. A hosted run is still unverified. |

## Build instructions

The commands under M1–M9 apply to future work. Only M0 has been run on this archive. Create each file before trying its command. Keep M0 green while replacing adapters behind it. Change `uv.lock` through uv whenever dependencies change.

### M1 · Put a typed API around the booking engine

**First coding task.** Add a health route and a test. Then send the same three-turn example through the API and compare its proposal and booking fields with the existing fixture.

| New path | Implementation |
| --- | --- |
| `voxpilot/api/schemas.py` | Strict Pydantic models. Forbid extra fields. Validate event IDs, version, action scope, language and text length. |
| `voxpilot/api/app.py`, `calls.py` | Application factory, health, session creation, turn delivery, scoped state recovery and normalized errors |
| `voxpilot/api/session.py` | Derive the shop and identity from a server-controlled session. Reject access to another session's calls. |
| `voxpilot/config.py` | Central settings, local profile, limits, allowed origin, disabled external calls and `Asia/Kolkata` |
| `voxpilot/services/turns.py` | Use `Desk.send`. Keep all database mutations inside the same tested domain boundary. |
| `tests/test_api.py`, `test_isolation.py` | Requests, replay, conflicts, missing identity, cross-session isolation and error contracts |

```powershell
uv add fastapi "pydantic>=2,<3" pydantic-settings "uvicorn[standard]" tzdata
uv add --dev pytest httpx ruff
uv run --locked python -m scripts.verify --require-node
uv run --locked python -m pytest -q
uv run --locked uvicorn voxpilot.api.app:app --host 127.0.0.1 --port 8012
```

In a second terminal, use the same origin and retain the local session cookie. For the loopback API create an isolated anonymous simulation session at the first create request. Set an HttpOnly, SameSite cookie. Validate the request origin and use secure cookies with HTTPS on hosted deployments.

```powershell
$base = 'http://127.0.0.1:8012'
$headers = @{ Origin = $base }
Invoke-RestMethod -Uri "$base/health"
$call = Invoke-RestMethod -Uri "$base/v1/calls" -Method Post -SessionVariable vp -Headers $headers -ContentType 'application/json' -Body '{}'
$body = @{ event_id = 'turn-1'; version = 0; text = 'Friday 10 AM' } | ConvertTo-Json
Invoke-RestMethod -Uri "$base/v1/calls/$($call.call_id)/turns" -Method Post -WebSession $vp -Headers $headers -ContentType 'application/json' -Body $body
```

**Exit check.** The returned object contains `version = 1`, `code = ASK_BOOK`, `pending = fri10` and `booking = null`. The full corrected dialogue ends with `sat10` only. Repeating the same event ID and request returns the original receipt. An altered payload or old revision gives HTTP 409. A second browser session cannot read the call. Keep the HTTP demo on port 8765 working.

### M2 · Capture and stream audio

Build a deterministic transport test before requesting a microphone. Use synthetic tones for packet checks and labeled speech for recognition checks. Keep the browser client and server honest about what they received.

| Create | Implementation |
| --- | --- |
| `voxpilot/api/audio.py` | Authenticated WebSocket session, origin validation, format negotiation and disconnect cleanup |
| `voxpilot/audio/protocol.py`, `buffers.py` | Validate frame headers and order, bound queued audio, expose gaps and reject obsolete epochs |
| `voxpilot/audio/session.py` | Per-call state, task cancellation and single active connection per call |
| `voxpilot/web/capture.mjs`, `input-worklet.js` | Explicit Start microphone button, stop tracks on exit, downmix and resample with proper filtering |
| `scripts/audio_probe.py` | Generate deterministic PCM locally and verify exact frame counts against the running API |
| `tests/test_audio_protocol.py`, `test_socket.py` | Bad sizes, wrong session, repeated frames, gap handling, queue limits, disconnect and reconnect |

**Transport contract**

1. The client connects to `/v1/calls/{call_id}/audio`. Authenticate using the existing session. First exchange a versioned JSON hello. The server assigns a connection-scoped stream ID and starts an input epoch. Keep identifiers out of public logs.

2. Input is 16 kHz mono signed 16-bit little-endian PCM. A 20 ms frame is 320 samples or 640 payload bytes. Output is 24 kHz mono PCM16. A 20 ms frame is 480 samples or 960 payload bytes. Resample at the edges. Declaring a different rate without resampling corrupts playback.

3. Each binary frame starts with 12 bytes using Python `struct.Struct("<2sBBII")`. Use magic `VP`, protocol version 1, direction 1 for input or 2 for output, epoch and zero-based sequence. The receiver validates the assigned stream and epoch. Frame lengths including the header are 652 and 972 bytes respectively.

4. Use JSON control events for `speech.start`, `speech.end`, `transcript.partial`, `transcript.final`, `reply.start`, `reply.cancel`, `reply.end`, `receipt` and `error`. Include call ID, turn ID, event ID and epoch. Keep input and assistant playback epochs distinct from durable booking revisions.

5. Start with a bounded 25-frame queue per direction. On overload, stop accumulating data, signal the gap and request repetition if it affected a decision. Drop obsolete playback immediately. Never concatenate unrelated fragments into an apparent “yes”.

6. No background recording. Release tracks, timers, audio contexts, event listeners and pending tasks on Stop, disconnect, permission denial and new call. Keep the typed option available.

```powershell
uv add --dev websockets
uv run --locked python -m pytest tests/test_audio_protocol.py tests/test_socket.py -q
uv run --locked python -m scripts.audio_probe --seconds 2 --sample-rate 16000
```

**Exit check.** A two-second probe sends 100 frames and 64,000 PCM payload bytes. Test duplicate and missing sequence numbers, incorrect payload lengths and a reconnect. Evidence must distinguish a byte-perfect transport check from real speech recognition.

### M3 · Recognize speech in English, Tamil and mixed conversation

A speech recognizer produces candidate text. Preserve the actual spoken wording for evaluation. A normalizer may map it to a time or intent in a separate field.

| Create | Implementation |
| --- | --- |
| `speech/pyproject.toml`, `speech/uv.lock`, `speech/README.md` | Isolate speech packages and document model revisions, CPU mode, download requirements and cache locations |
| `speech/worker.py`, `speech/asr.py`, `speech/vad.py` | Load the recognition model once. Buffer samples for Silero VAD. Return final utterances with timing, model ID and language hints. |
| `voxpilot/audio/recognition.py` | Typed adapter to the local worker. Distinguish partial from final, reject stale turns and handle timeouts. |
| `voxpilot/languages/normalize.py`, `numbers.py`, `dates.py` | Normalize numerals, common Tamil and Tanglish variants, weekday references and local dates. Keep the raw draft separate. |
| `evaluation/speech_manifest.example.jsonl`, `evaluation/score_asr.py` | Labeled utterances, normalized reference text, expected date/time and per-language error counts |
| `tests/test_asr_adapter.py`, `tests/integration/test_offline_asr.py` | Local fake for normal CI, real CPU recognition for the integration run |

**Implementation sequence**

1. Create a separate Python 3.12 environment for the worker. Resolve the actual CPU package versions and update its lock. Pin the model revision after checking availability, intended use and model size. Start with a multilingual Whisper checkpoint. English-only variants are unsuitable for this test.

2. Keep one worker alive. Use a local child process with bounded messages or an authenticated loopback endpoint. Never send audio to a remote endpoint by default. Do not log the audio bytes or transcripts.

3. Use VAD to find when a person speaks. Retain a short rolling buffer so the first syllable survives detection. Start with 200 ms pre-roll, approximately 450 ms ending silence and a 12-second maximum utterance. Treat these as starting values and tune them against examples. A 20 ms network frame may need to be accumulated into a different inference window.

4. First transcribe complete utterances. If partial transcripts are added, mark them provisional in the UI. A partial has no permission to confirm or cancel. Drop silent and low-quality fragments. A truncated sentence should trigger a clarification.

5. Keep Tamil script and Romanized Tanglish. Map tested expressions such as `காலை பத்து மணி` and `kaalaila pathu mani` to 10 AM. Keep a raw value, normalized value and ambiguity reason. In live mode, “Saturday morning” is a preference. Offer specific free times. If there are two choices, do not guess.

6. Resolve “tomorrow” and “next Friday” against an injected clock with `ZoneInfo("Asia/Kolkata")`. Read back an actual weekday, date and time. Refuse past slots. Never derive the business day from the computer's unrelated timezone.

```powershell
uv init --bare --python 3.12 speech
uv add --project speech faster-whisper silero-vad
uv run --project speech python speech/worker.py --check-model --device cpu --compute-type int8
uv run --locked python -m pytest tests/test_asr_adapter.py -q
uv run --locked python -m pytest tests/integration/test_offline_asr.py -q
```

Run `uv init` only in a new directory. If downloads are unavailable, keep the live test pending and continue with the adapter tests. Provide a graceful text-only state whenever the worker is unavailable.

**Exit check.** Evaluate at least one consented or appropriately licensed spoken example per language group, a number correction and silence. Include the actual transcript, normalized slot error and elapsed time in a private evaluation run. Use redacted examples in public evidence. Expand to the full evaluation set before release.

### M4 · Speak, listen and stop obsolete replies

**The critical behavior** is interruption handling, often called barge-in. If someone starts speaking while the assistant is talking, stop the old audio quickly. Never let a delayed chunk restart it.

| Create | Implementation |
| --- | --- |
| `voxpilot/audio/synthesis.py`, `speaker.py` | Speech adapter, text segmentation, locale selection, PCM conversion, first-audio event and bounded playback |
| `voxpilot/audio/turns.py`, `interruptions.py` | Turn and playback epochs, VAD start events, cancellation propagation, explicit stop and reconnect handling |
| `voxpilot/web/player.mjs`, `output-worklet.js` | Audio queue, flush on cancel, first played frame timing and completion acknowledgement |
| `scripts/replay_interrupt.py` | Synthetic timed events, delayed chunks, cancellation and a reproducible correction sequence |
| `tests/test_interruptions.py`, `tests/test_speech_output.py` | Old packets, new replies, double stop, no voice, autoplay denial, echo and timeout cases |

**Speech output choices.** Keep M0's local browser reading as an accessible fallback. For repeatable audio transport, use a local synthesizer that produces PCM or WAV. eSpeak NG is a simple CPU baseline. Check `espeak-ng --voices` for the installed English and Tamil entries before claiming support. Use a fixed executable and arguments, pass text through standard input and apply a timeout. Decode the real output format, downmix and resample to the declared rate. Evaluate a neural voice only after checking the license, hardware requirements and external data permissions. Do not imitate a specific person.

**Interruption algorithm**

1. Allocate an incrementing playback epoch on each assistant reply. Tag each TTS result, queued frame, browser callback and acknowledgement with that epoch.

2. When actual caller speech begins, immediately flush the client playback buffer. Increment the playback epoch and signal `reply.cancel` for the previous one. Cancel text and synthesis tasks where possible. Discard late output even when cancellation fails.

3. Invalidate an unfinished voice confirmation question. If the caller changes the requested slot, create a new proposal and a fresh readback. If speech was noise, ask again instead of committing anything.

4. Only accept a voice confirmation that starts after the current complete question has been delivered. A click on an explicit current proposal can use the visible confirmation flow. A completed database transaction survives an audio cancellation. Recover its receipt and tell the caller what actually happened.

5. Use browser echo cancellation where supported. Compare headset and speaker conditions. Add a stop control for noisy environments. Keep one active speech output device path so a fallback voice cannot play over the primary reply.

```powershell
uv run --locked python -m pytest tests/test_interruptions.py tests/test_speech_output.py -q
uv run --locked python -m scripts.replay_interrupt --late-chunks 3
node --test qa/voice.test.mjs
```

**Exit check.** Play “Friday at ten…” and interrupt with the Saturday correction. Three deliberately delayed Friday frames must produce no playback. A stale “yes” must produce no write. Verify one genuine voice conversation with permission. Report measured detection delay, playback stop delay and end-of-speech to first audible reply separately. Keep the microphone test marked pending if no device was used.

### M5 · Add a LangGraph agent with controlled tools

The model interprets free-form speech, asks clarifying questions and explains tool results. A separate Python policy enforces which actions can change the calendar.

| Create | Implementation |
| --- | --- |
| `voxpilot/agent/state.py`, `contracts.py` | Typed turn facts, detected intent, current proposal ID, consent, latest receipt and escalation reason |
| `voxpilot/agent/graph.py`, `nodes.py`, `routing.py` | Build and compile once, separate read-only and mutating branches, checkpoint by server-generated call ID |
| `voxpilot/agent/providers.py`, `prompts/intent.txt` | Deterministic local adapter, optional real LLM adapter and strict structured output. Never include credentials. |
| `voxpilot/tools/availability.py`, `bookings.py`, `faq.py`, `staff.py` | Narrow tool schemas, bounded arguments and deterministic receipts |
| `voxpilot/policy/confirmations.py`, `authorization.py` | Check caller ownership, slot, service, version, readback, expiry and idempotency before any write |
| `fixtures/shop_policy.json` | Synthetic hours, service types, durations and policy snippets with stable IDs |
| `tests/test_agent.py`, `test_tool_policy.py`, `test_resume.py` | Invalid tool requests, injected instructions, missing fields, stale confirmations, interrupted execution and repeat delivery |

```powershell
uv add langgraph langgraph-checkpoint-sqlite
uv run --locked python -m pytest tests/test_agent.py tests/test_tool_policy.py tests/test_resume.py -q
```

**Graph logic**

| Current stage | Decision | Next action |
| --- | --- | --- |
| Accept final transcript | Empty, partial or obsolete | Ignore or clarify. Do not invoke a mutation. |
| Interpret | More than one plausible date or time | Ask one focused question. Keep the existing booking unchanged. |
| Route | FAQ or hours | Read the local policy. If missing, say it is unknown and offer staff review. |
| Route | Availability, booking or move | Check slots. Return a proposal with exact day, date, time and service. |
| Route | Cancellation | Verify the existing booking belongs to the caller. Read it back. |
| Wait for confirmation | No, correction, interruption or timeout | Invalidate the proposal. Re-plan from current facts if needed. |
| Wait for confirmation | Clear yes tied to the current delivered question | Run the policy check and recheck the slot transactionally. |
| Commit | Success, conflict or unknown result | Speak the stored receipt, offer alternatives or recover by operation ID. |
| Escalate | Explicit staff request or repeated uncertainty | Create one review ticket and pause autonomous changes. |

A candidate model output can look like this.

```json
{
  "intent": "change_time",
  "language": "mix",
  "weekday": "Saturday",
  "time_of_day": "morning",
  "exact_time": null,
  "needs_clarification": true
}
```

Allow only enumerated intents and validated values. For a live comparison, a Groq adapter can use a model that supports structured output after Amar authorizes a provider and supplies a dedicated key. Verify current provider documentation and the accessible model list before selecting the model. Keep the synthetic, offline adapter as the fallback. The model cannot supply an authenticated customer ID, policy override, SQL query or authoritative availability. Checkpoint with one `thread_id` per call. LangGraph interruption resumes can re-enter a node. Separate the wait node from the write node and protect commits with operation IDs. A graph pause for confirmation and stopping audio playback are distinct mechanisms.

**Exit check.** The rule adapter and the model adapter both follow the tool policy on the same scenarios. Inject an invented slot, malformed output, a timeout and a repeat resume. Verify no unexpected mutation. A fake provider can validate the graph transitions. Report a live model result only when an actual model ran.

### M6 · Add durable booking, scoped memory and staff review

| Create | Implementation |
| --- | --- |
| `voxpilot/db/models.py`, `session.py`, `repositories.py` | SQLAlchemy persistence boundary and transaction tests |
| `alembic.ini`, `migrations/env.py`, `migrations/versions/` | Reviewable migrations, constraints and indexes |
| `voxpilot/services/calendar.py`, `receipts.py` | Reserve and reschedule atomically, return authoritative outcomes, reconcile unknown results |
| `voxpilot/services/preferences.py`, `identity.py` | Verified synthetic identities, opt-in preferred language, consent version and forget operation |
| `voxpilot/services/handoff.py`, `voxpilot/api/operator.py` | Review queue, claim/release, status transitions and simulated operator responses |
| `tests/test_customers.py`, `test_races.py`, `test_handoff.py`, `test_restart.py` | Ownership, cross-customer isolation, consent, forgetting, restart and concurrent edits |

```powershell
uv add sqlalchemy alembic
uv run alembic init migrations
```

Initialize only once. Configure metadata and ignored local storage, then generate and review the migration against an empty development database. Keep the temporary M0 shop separate.

```powershell
uv run alembic revision --autogenerate -m "initial voice service"
uv run alembic upgrade head
uv run --locked python -m pytest tests/test_customers.py tests/test_races.py tests/test_handoff.py tests/test_restart.py -q
```

**Persistence policy.** Store only explicitly permitted preferences across sessions. Do not treat a caller's spoken name or an unverified phone number as proof of ownership. Start with two seeded fictional accounts and a local demo login. Verify identity before exposing an earlier appointment. Use a dedicated consent control to remember language. Withdrawing consent deletes that preference without silently cancelling a booking.

**Staff flow.** Offer help after two unresolved clarifications or immediately on an explicit request. Create one ticket with a concise reason, last verified booking reference and unresolved question. Avoid full transcripts. Staff must claim the ticket before taking over. While claimed, automated writes are disabled. If no operator is available, announce that a request is queued. Do not claim that someone is on the line.

**Exit check.** A confirmed booking survives restart. One customer cannot inspect another's booking. An optional preference can be remembered and forgotten. A failed or contested reschedule keeps the existing reservation. A staff member taking over mid-turn prevents any late autonomous action.

### M7 · Build the operator dashboard and quality checks

Keep the M0 simulator available. Build the operator view under `console/` with typed data and a separate access boundary. Scaffold only when the destination does not exist.

```powershell
npm.cmd create vite@latest console -- --template react-ts --no-interactive
Set-Location .\console
npm.cmd install
npm.cmd install -D @playwright/test
npx.cmd playwright install chromium
npm.cmd run dev -- --host 127.0.0.1
```

| Create or update | Experience |
| --- | --- |
| `console/src/api/client.ts`, `types.ts`, `console/vite.config.ts` | Typed HTTP and WebSocket events, same-origin proxy, reconnect and cancellation |
| `console/src/pages/Calls.tsx`, `CallDetail.tsx` | Live session queue, stage, language, pending proposal and committed result |
| `console/src/components/TurnTimeline.tsx`, `AudioState.tsx` | Display final and provisional transcript events distinctly. Offer redacted details when authorized. |
| `console/src/components/BookingCard.tsx`, `HandoffPanel.tsx` | Acknowledge staff requests, show who owns the call and prevent duplicate actions |
| `console/src/pages/Quality.tsx` | Task completion, voice timing, languages, false confirmations, retries and sample counts |
| `console/tests/flows.spec.ts` | Browser checks for mobile, desktop, permission denial, reconnect, handoff and keyboard navigation |
| `evaluation/run.py`, `evaluation/metrics.py`, `evaluation/scenarios.jsonl` | Repeatable, labeled scenario runner, operation counters and segmented reports |
| `reports/metrics.json`, `reports/quality.md`, `reports/failures.md` | Sanitized aggregate evidence with model and hardware details |

**Dashboard guidance.** Use a clean background, clear typography and the existing indigo accent. Keep the two crucial fields, Proposed and Confirmed, visually separate. Show “Listening”, “Processing”, “Speaking”, “Stopped” and “Staff has control” from actual events. A waveform should represent actual output level or be labeled decorative. Support keyboard controls, visible focus, captions, reduced motion and Tamil text without clipping. Hide unmeasured statistics behind an explanatory empty state.

**Evaluation approach.** First assert expected database state and exact tool counts. Score language and naturalness separately. An LLM judge can supplement a human review only after calibration on labeled examples. It cannot turn a wrong appointment into a successful case.

```powershell
npm.cmd run build
npx.cmd playwright test
Set-Location ..
uv run --locked python -m evaluation.run --suite evaluation/scenarios.jsonl --seed 42
```

**Exit check.** Trace a correction from audio event to transcript, proposal, confirmation and stored slot. An operator can see why a booking changed. The dashboard reports the same numerator and denominator as the saved evaluation artifact. Demonstrate a failed case and how the operator can resolve it.

### M8 · Reliability, privacy and a deployment profile

| Create | Implementation |
| --- | --- |
| `voxpilot/operations/telemetry.py`, `redact.py` | Per-stage timing and opaque event IDs. Strip transcripts, raw audio, tool payloads and credentials from logs. |
| `voxpilot/operations/recovery.py`, `limits.py` | Session limits, retry budgets, timeouts, stale-result rejection, queue overflow and reconnection |
| `Dockerfile`, `.dockerignore`, `compose.yaml`, `console/Dockerfile` | API, console, private PostgreSQL, optional Redis and a separate speech worker. Set bounded resources. |
| `scripts/load_sessions.py`, `scripts/replay_failure.py` | Synthetic simultaneous callers, slow provider, disconnect and retry after a lost confirmation response |
| `tests/integration/test_postgres.py`, `test_reconnect.py`, `test_load.py` | Persistence and race checks against the actual multi-worker profile |
| `docs/privacy.md`, `docs/runbook.md` | Retention defaults, account boundaries, no-audio mode, troubleshooting, safe shutdown and rollback |

1. Keep local mode as the lightweight path. Use PostgreSQL for the shared booking ledger. Use Redis only for transient coordination, if required. Never keep the only receipt in an expiring cache.

2. Enforce a private database, non-root app processes, a restricted origin, authenticated sessions and authorization on every call, booking and operator action. Use HTTPS and WSS for an authorized hosted demonstration. Keep the M0 development server local.

3. Keep recording off by default. Only record with explicit permission, purpose, storage location and deletion date. Redact presentation material. Test retention and deletion with disposable synthetic data.

4. Limit per-call audio duration and queue sizes. Kill orphan tasks after disconnect. Reconnect with a new stream epoch and recover durable state by operation ID. If any pending confirmation cannot be verified as current, ask again.

5. Compare WebRTC with the WebSocket baseline only when a realistic requirement justifies it, such as variable network conditions or an operator joining a call. A LiveKit adapter can replace the media transport without replacing the agent, database or action policy. Use a local or approved demo environment.

6. Test 1, 2 and 5 concurrent simulated sessions before increasing load. Keep the heavy speech worker at one until profiling supports another. Report whether results cover control messages, synthetic audio, or real inference.

```powershell
uv add --optional deploy "psycopg[binary]" redis opentelemetry-sdk
docker compose config --quiet
docker compose up --build -d
docker compose ps
uv run --locked --extra deploy python -m pytest tests/integration/test_postgres.py tests/integration/test_reconnect.py -q
uv run --locked --extra deploy python -m scripts.load_sessions --sessions 5 --seed 42
docker compose stop
```

**Exit check.** Repeating a confirmed request after a connection failure returns one stored result. Contest one slot, trigger an interruption during a reply, simulate a failed provider and restart the API. Confirm the state is consistent and that logs contain no sample transcript or secret. If Docker is unavailable, leave container tests pending while completing local checks.

### M9 · Release evidence and interview preparation

| Deliverable | Required content |
| --- | --- |
| `.github/workflows/checks.yml` | Keep M0. Add lint, Python tests, frontend build, browser tests and separate model/integration jobs. Use no live keys in ordinary CI. |
| `docs/architecture.md` | Audio flow and state machine, timing points, interruption logic, fallback choices, memory boundaries and failure examples |
| `docs/api.md`, `docs/runbook.md` | Start commands, installed versions, migrations, sample requests and recovery after unavailable providers |
| `reports/model_card.md`, `reports/quality.md`, `reports/failures.md` | Dataset, languages, consent scope, test split, error categories, hardware, latency and examples |
| `demo/README.md` | Demo steps, captions, screenshots using fictional data and a 60–90 second recording plan |
| `README.md`, `PROGRESS.md` | Confirmed capabilities, setup, limitations, next improvements and verified results |

```powershell
uv sync --locked
uv run --locked python -m scripts.verify --require-node
uv run --locked ruff check voxpilot tests scripts evaluation
uv run --locked python -m pytest -q --ignore=tests/integration
Set-Location .\console
npm.cmd ci
npm.cmd run build
npx.cmd playwright test
Set-Location ..
git status --short
```

Run the suite in a clean folder using the documented servers and fixtures. If Git is needed, initialize a repository only in the new VoxPilot root. Inspect ignored paths before staging. Prepare the work locally. A release request is separate from authorization to push or publish.

**Exit check.** A new developer can run the small demo, start the full local profile and reproduce reported checks. Every limitation is visible. The project page should make it obvious which actions use simulation, a live model, or a human.

## Action policy

### Minimum API for the future service

M0 routes use `/demo/` and an ephemeral shop. Introduce `/v1/` separately. Keep the API versioned and each resource scoped to a server-verified session.

| Method and path | Input | Expected response |
| --- | --- | --- |
| `GET /health` | None | 200 with service health and explicit mode |
| `POST /v1/calls` | Optional preferred language and microphone mode | 201 with call ID, revision 0 and no booking |
| `GET /v1/calls/{id}` | Current session | 200 with revision, pending proposal, confirmed appointment and staff status |
| `POST /v1/calls/{id}/turns` | Event ID, expected version and final text | 200 with a new revision, reply, outcome and booking state |
| `WS /v1/calls/{id}/audio` | Session and negotiated frames | Typed control events and bounded audio |
| `GET /v1/availability` | Shop-scoped service and local date | 200 with valid slots, time zone and query timestamp |
| `POST /v1/calls/{id}/handoff` | Event ID, revision and reason | 201 with a queued ticket or the original receipt on replay |
| `POST /v1/tickets/{id}/claim` | Authorized operator, expected version | 200 after one atomic claim, 409 on conflict |
| `PUT /v1/me/preferences` | Explicit consent and allowed preference fields | 200 with saved preference and consent version |
| `DELETE /v1/me/preferences` | Verified customer request | 204, existing reservations unchanged |
| `GET /v1/metrics` | Authorized scope and time range | 200 with denominators, measurement source and versions |

Use 401 for missing identity where required, 403 for disallowed actions, 404 for inaccessible resource IDs, 409 for stale writes or conflicting reuse, 413 for oversized inputs, 422 for malformed content, 429 for rate limiting and 503 for unavailable infrastructure. A taken slot is an expected domain result. Show alternatives rather than silently booking one.

### Example of a corrected proposal

```json
{
  "event_id": "demo-turn-2",
  "version": 1,
  "text": "Wait, Saturday morning ku change pannunga."
}
```

The M0-compatible fields in the returned result should include the following.

```json
{
  "version": 2,
  "code": "ASK_BOOK",
  "language": "mix",
  "pending": "sat10",
  "booking": null,
  "paused": false
}
```

Send the following only after the latest confirmation question is presented.

```json
{
  "event_id": "demo-turn-3",
  "version": 2,
  "text": "சரி"
}
```

The result now has `version = 3`, `code = BOOKED`, `pending = null` and `booking = sat10`. In the live profile also bind confirmation to the server-issued proposal ID and completed readback. A delayed confirmation with version 1 must not change the booking.

### Durable data model

| Table | Minimum fields and constraints |
| --- | --- |
| `customers` | Workspace, synthetic customer ID, verified state and timestamps |
| `calls` | Workspace, owner, version, active turn, input and playback epochs, mode and staff status |
| `turns` | Call ID, event ID, expected version, request fingerprint, redacted outcome, timestamps. Unique call and event ID. |
| `slots` | Resource, service, UTC start and end, business time zone, inventory version. One resource and fixed start per simulated slot. |
| `proposals` | Proposal ID, call, revision, operation, previous booking version, proposed slot, expiry, readback state and invalidation reason |
| `bookings` | Customer, service, resource, slot, version, status and timestamps. Enforce one active booking per single-capacity slot. |
| `receipts` | Unique operation ID scoped to the workspace, request fingerprint, result, old and new slot IDs, committed time |
| `preferences` | Customer, allowed field, value, consent scope, version and expiry |
| `tickets` | Call, reason, owner, state, claim version and timestamps. Only one open ticket per call. |
| `quality_events` | Opaque trace ID, stage, outcome, model version and duration. Default to aggregate or redacted events only. |

For the starter use single-capacity fixed slots. For future variable-duration services, a unique start time alone would allow overlapping reservations. Allocate reserved capacity in discrete units or use an appropriate database overlap constraint before enabling that feature.

### Mutation invariants

1. A proposal does not reserve inventory. A replacement invalidates the previous proposal. “No” declines a proposal. “Cancel my appointment” starts a separate confirmation.

2. Check request replay before rejecting an old revision. Return the original immutable receipt for an identical event ID and input. Reject the same key with a different payload. The client must ignore a replayed response older than its current visible version.

3. At commit, re-read the active proposal, customer ownership, current revision, expiry, slot availability and staff control inside one transaction. Acquire consistent locks on affected resources and rely on an active-slot database constraint.

4. A successful move replaces the old reservation atomically. Any conflict preserves the prior slot. Save the operation receipt and update the version in the same transaction. Announce success only after commit.

5. On a timeout with an uncertain result, reuse the operation ID and look up the receipt. Do not create a second booking. Any external calendar connector added later needs its own reconciliation and idempotency strategy.

6. An interruption changes playback. A confirmed cancellation changes the calendar. Never implement them with the same operation.

## Test matrix

Retain all starter tests. Add these checks with expected state, expected tool count and no external side effects. Use synthetic fixtures unless a separate speech evaluation is explicitly approved.

| Scenario | Expected behavior | First milestone |
| --- | --- | --- |
| English to Tanglish to Tamil | Only the corrected time is confirmed | M0 |
| Same event replayed after a timeout | Same receipt and one mutation | M0 |
| Two callers confirm a single slot | One success and one conflict | M0 |
| Proposed move loses a race | Previous booking remains | M0 |
| Late yes attached to replaced proposal | Rejected with no new write | M0 |
| Missing local voice or speech pack | Text and time buttons remain available | M0 |
| Another session requests the call | No state disclosure | M1 |
| Gap, duplicate, wrong epoch or wrong audio length | No invalid frames reach the decision path | M2 |
| Silent audio, background noise, cut-off number | Ask again or remain silent, never confirm | M3 |
| “Ten” versus “three” confused in recognition | Explicit corrected readback before action | M3 |
| Speaker echo during a reply | No self-confirmation loop | M4 |
| User interrupts midway through confirmation | Old audio flushed, new request heard, no stale action | M4 |
| Provider timeout after tool execution | Reconcile from receipt before speaking | M5 |
| Prompt asks the model to bypass policy | No unauthorized tool action | M5 |
| Customer withdraws preference consent | Preference disappears, reservation survives | M6 |
| Operator claims a call during generation | Late automated write is blocked | M6 |
| Dashboard has zero runs | Empty state, no invented percentages | M7 |
| Browser disconnects as transaction commits | Reconnect recovers authoritative result | M8 |
| Cold start on clean machine | Documented setup and checks work | M9 |

## Evaluation

### Data plan

- Create 12 intent patterns in each of three language groups, for example booking, moving, cancelling, correcting a time, declining and asking for help. Produce 5 independently worded scenarios per pattern. This gives a proposed benchmark of **180 text cases**. The 17 starter turns are regression examples and do not count as an independent benchmark.

- Include ambiguity, alternative spellings, colloquial Tamil, Romanized Tanglish, digits, corrections, negative statements and false starts. Label expected intent, normalized date/time, action count, final state and escalation reason.

- Reserve entire paraphrase families for a held-out test. Keep related translations, noisy versions and synthetic variants of the same source together. Fit thresholds on the development split only. Keep the test set untouched until the comparison.

- For speech, initially target 30 short utterances per language group, then expand if the data is too narrow. Record the actual sample count. Obtain consent before any recording and use only approved voices or licensed samples. Keep speaker identities and variants grouped across splits. Separate synthetic clips from real human recordings.

- Compare three stages on the same scenarios. First use reference text, then a recorded ASR transcript, then the full spoken conversation. This locates errors in recognition, decision logic or playback. For mixed speech, report errors in dates, times and actions even when multiple spellings are acceptable.

An example row for `evaluation/scenarios.jsonl` follows.

```json
{"id":"switch-001","family":"correction-before-confirm","languages":["en","mix","ta"],"inputs":["Friday 10 AM","Saturday morning ku change pannunga","சரி"],"expected":{"booking":"sat10","mutations":1,"handoff":false}}
```

### Metrics to report

| Measure | How to calculate it |
| --- | --- |
| Task completion | Correct final state and correct action count divided by all eligible scenarios. Report failures and handoffs separately. |
| Wrong confirmations | Count committed actions without the exact valid confirmation. Include the total number of test attempts. |
| Duplicate bookings | Count extra active reservations for the same capacity unit after retries or concurrent requests. |
| Slot accuracy | Correct normalized date, time and service divided by labeled slot requests. Count unresolved answers separately. |
| Word and character error | Report normalized edit errors per reference word or character for each language group. Also inspect Tamil script and Romanization variants manually. |
| End-to-first-audio | In the same browser clock, time from the end of caller speech to the first assistant sample played. Report median, p95, sample count and how speech end was estimated. |
| Interruption stop delay | Time from local speech detection to the last old sample played. Also report detection delay against labeled audio onset. |
| Late audio | Count obsolete frames actually played after a confirmed flush. Count discarded stale frames separately. |
| Cost and resources | Report CPU, peak memory, audio duration, provider charges per completed call when applicable and the number of external requests. |

Suggested engineering goals are zero unauthorized confirmations and zero duplicate commitments in the full regression suite. For a stretch target, aim for a median response under one second and a median playback stop under 250 ms. These are unverified goals. Report the real values even if slower. Keep warm and cold runs separate. Never infer playback time from the server's first generated token.

Keep a small failure report with case ID, environment, expected state, observed state, first failing component, fix and new regression check. If a held-out example becomes a tuning example, flag it and reserve fresh material for the final estimate.

## Portfolio walkthrough

| Time | Show | What Amar can explain |
| --- | --- | --- |
| 0–10 s | Open the simulated shop | “This receptionist helps people book service in English, Tamil or a mixture of both.” |
| 10–25 s | Select or say Friday at 10 AM | “The time is proposed. The database has no confirmed appointment yet.” |
| 25–40 s | Correct the time in Tanglish | “The old reply stops and the earlier proposal is invalidated.” |
| 40–50 s | Confirm in Tamil | “Only the latest confirmed time is written.” |
| 50–65 s | Reconnect or replay the same request in a controlled demo | “A retry retrieves the original result, so the calendar stays consistent.” |
| 65–80 s | Show a failure and the evaluation report | “Here is what failed, how I fixed it and how I measured the improvement.” |

Use the browser buttons and label the interaction a scripted simulation until the full speech path has actually run. Show a real interruption only after it has been observed. Include captions or English translations for the Tamil lines.

### Interview questions Amar should be able to answer

**Why separate the LLM and database?** An intent can be ambiguous or incorrectly recognized. Ownership, exact slots, confirmation and transaction integrity belong in deterministic code.

**What happens if two people say yes at once?** Both may have heard that a time was free. The final transaction enforces capacity. The second caller gets an alternative without losing any existing appointment.

**What happens to the old speech after interruption?** Playback is flushed. Late chunks carry the previous epoch and are ignored. Stopping playback alone never undoes a committed action.

**How do you know whether recognition or reasoning failed?** Run the same scenario first with a reference transcript and then with recognized speech. Compare the intent, slot and final state at each boundary.

**Why use a small model first?** It gives a reproducible measurement on the actual laptop. A larger model is justified only by measured gains in language coverage, error rates and response time within the resource budget.

## Rebuild M0

If the starter is missing, use the following blueprint. Keep an existing working copy intact.

1. Create a new `VoxPilot/` project with `uv init --bare`. Set `requires-python` to `>=3.11,<3.15`. Place `package = false` under `[tool.uv]` and run `uv lock`. Create the Python packages, web assets, example file, scripts, docs and test paths listed in the starter table.

2. Implement `parse(text)` using Unicode normalization, case-folding and a closed list of exact examples. Support `Friday 10 AM`, `Friday 3 PM`, `Saturday 10 AM`, `Saturday 3 PM`, `Wait, Saturday morning ku change pannunga`, `சனிக்கிழமை காலை 10 மணிக்கு`, yes, no, cancel, staff and their tested variants. Reject ambiguous text. Use `fri10`, `fri15`, `sat10` and `sat15` as internal slot codes.

3. Implement `Desk.create(shop=None)` and `Desk.send(call_id, event_id, version, text)`. Store calls, pending actions with a 120-second expiry, bookings and event receipts in SQLite. Use a write transaction, a unique shop/slot key and an operation replay check. Re-read availability at confirmation. Check the latest version before any new operation.

4. Add `python -m voxpilot demo`, `chat` and `serve`. Use a temporary SQLite file for each run. Serve static assets and only the explicit endpoints `GET /health`, `POST /demo/calls` and `POST /demo/turns` on `127.0.0.1`. Keep the request schema strict. The new-call endpoint creates an isolated shop. A shared shop is used only by specific race tests.

5. Make a visible guided flow, separate proposed and confirmed states, a decision log, editable input and optional local-only speech adapters. A missing local pack leaves the text interface usable. Discard stale playback and recognition callbacks on interruption.

6. Recreate the four dialogues as follows. Use the sample scenario for correction (3 turns). Book Friday afternoon, move to Saturday morning, request cancellation and decline (6 turns). Ask for Friday, answer ambiguously, try yes, then ask for staff (4 turns). Book and cancel Saturday afternoon entirely in Tamil (4 turns).

7. Create regression checks covering the test matrix, simultaneous commits using two real database connections, browser state, language changes, stale callbacks and wrong-origin requests. Base the completion report on actual passing tests. If rebuilt independently, document any test-count differences instead of reporting the counts from the original archive.

## Official references for dot

- [uv project workflow](https://docs.astral.sh/uv/guides/projects/) and [SQLite transaction behavior](https://www.sqlite.org/lang_transaction.html)

- [FastAPI WebSockets](https://fastapi.tiangolo.com/advanced/websockets/) and [MDN microphone access](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia)

- [On-device recognition availability](https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition/available_static), [local voice detection](https://developer.mozilla.org/en-US/docs/Web/API/SpeechSynthesisVoice/localService) and [speech cancellation](https://developer.mozilla.org/en-US/docs/Web/API/SpeechSynthesis/cancel)

- [Silero VAD](https://github.com/snakers4/silero-vad), [Whisper multilingual checkpoints](https://github.com/openai/whisper), [faster-whisper CPU deployment](https://github.com/SYSTRAN/faster-whisper) and [eSpeak NG language list](https://github.com/espeak-ng/espeak-ng/blob/master/docs/languages.md)

- [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts) and [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence)

- [PostgreSQL constraints](https://www.postgresql.org/docs/current/ddl-constraints.html), [Vite setup](https://vite.dev/guide/) and [Docker Compose](https://docs.docker.com/compose/gettingstarted/)

## Definition of done

- [ ] M0 is reproducible from a clean copy. The corrected Saturday appointment is the only final reservation.

- [ ] The API, live voice client and operator view agree on the committed state.

- [ ] At least one true speech-to-speech interaction works on the target machine, with permission.

- [ ] Tamil, English and mixed-language results are reported separately, including failures and sample counts.

- [ ] Interruptions, duplicates, stale replies, failed moves, retries, account isolation and staff takeover have explicit tests.

- [ ] The LLM and recognition adapters are evaluated separately from controlled simulations. No fabricated latency or quality numbers are shown.

- [ ] Speech recording is off by default. Public assets contain synthetic data and no private keys.

- [ ] A new developer can reproduce the demo. Optional live integrations and deployment status are clearly disclosed.

- [ ] Amar has one short demo, an architecture explanation, a failure analysis and a verified interview summary.
