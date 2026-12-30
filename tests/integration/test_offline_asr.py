"""Real model test, explicitly opts in and requires locally cached pinned checkpoint."""

import asyncio
import os

import pytest

from voxpilot.audio.recognition import WorkerClient


@pytest.mark.skipif(
    os.environ.get("VOXPILOT_REAL_ASR") != "1", reason="real local ASR not requested"
)
def test_real_cpu_model_silence():
    async def run():
        worker = WorkerClient(timeout=60)
        try:
            result = await worker.recognize(bytes(32000))
            assert (
                not result.text
                and result.uncertain
                and "Systran/faster-whisper-tiny" in result.model
            )
        finally:
            await worker.close()

    asyncio.run(run())
