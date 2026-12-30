# Instructions for dot

You are building Amar's second portfolio project, **VoxPilot**, a multilingual bike-service voice receptionist. Keep it separate from DocuMind, Deep Research Agent and the portfolio website.

1. Extract the archive into a fresh project location if needed. It already contains a `VoxPilot` directory. Use the root that contains this file and `pyproject.toml`. Preserve any existing work. Read `README.md`, `PROGRESS.md` and `VoxPilot_Roadmap.md` before editing.
2. In Windows PowerShell run `uv run --locked python -m scripts.verify --require-node`. Expect 30 Python tests and eight JavaScript adapter tests. The four dialogues contain 17 checked turns. Try `uv run --locked python -m voxpilot serve` on loopback and run the guided example. Do not open the microphone on Amar's behalf.
3. Begin with the first unfinished milestone in `PROGRESS.md`. Initially it is M1. Implement the roadmap in order, preserve M0 and keep each working path runnable. Create all required files, test the smallest complete change and fix regressions. Continue with available local work without stopping for routine choices.
4. Use the same Python booking rules for the CLI, API and future agent. Speech and language models can propose actions. A validated, fresh confirmation is required before any booking change. Never let partial transcripts or stale replies trigger actions. Keep utterances, tool results and audio events distinguishable.
5. Keep synthetic data, one CPU worker, no external inference and no recording as defaults for the 8 GB Windows laptop. Keep secrets in ignored local files. Never pull credentials from other projects. Obtain approval before using paid services, uploading data, placing calls, contacting anyone, pushing code or publishing. If a service is unavailable, record that limitation and test independent paths.
6. Update `PROGRESS.md` at each milestone with changed files, commands, observed results, remaining limitations and the next specific task. Teach one key idea in a few sentences and provide one command Amar can run. Distinguish simulations, browser tests, real model inference and physical microphone tests. Never report a goal as a result.

The first live-voice target is one genuine microphone turn, one verified transcript and one interruptible spoken reply. Measure the actual path before adding additional deployment infrastructure.
