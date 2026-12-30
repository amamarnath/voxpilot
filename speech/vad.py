"""Validate the bundled ONNX Silero VAD without importing PyTorch."""


def check_vad():
    from faster_whisper.vad import get_vad_model

    return get_vad_model()
