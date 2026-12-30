# Local speech worker
Use Python 3.12 CPU INT8, one worker and two CPU threads. The separate uv lock avoids adding inference wheels to the main API. Faster-whisper includes ONNX Silero VAD; no PyTorch install required.
Pinned MIT model: https://huggingface.co/Systran/faster-whisper-tiny/tree/d90ca5fe260221311c53c58e660288d3deb8d356 (78.2 MB repository). Model check explicitly downloads public files; runtime uses cache only.
From VoxPilot root:
```powershell
uv sync --project speech --locked
uv run --project speech --locked python speech/worker.py --check-model --device cpu --compute-type int8
```
The model check and a silence test do not establish English, Tamil or mixed-speech accuracy. Use consented or appropriately licensed fixtures and report separate language metrics. No speech is uploaded, recorded or written by the worker.
