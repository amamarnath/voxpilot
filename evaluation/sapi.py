"""Create fictional English test speech in memory, not from a microphone."""

import base64
import os
import subprocess


def sapi_pcm(text):
    if os.name != "nt":
        raise RuntimeError("Windows synthetic voice unavailable")
    code = """
    $ErrorActionPreference='Stop'
    Add-Type -AssemblyName System.Speech
    $speaker=New-Object System.Speech.Synthesis.SpeechSynthesizer
    $speaker.SelectVoice('Microsoft Zira Desktop')
    $stream=New-Object System.IO.MemoryStream
    $format=[System.Speech.AudioFormat.SpeechAudioFormatInfo]::new(16000,[System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,[System.Speech.AudioFormat.AudioChannel]::Mono)
    $speaker.SetOutputToAudioStream($stream,$format)
    $speaker.Speak($env:VOXPILOT_SYNTH_TEXT)
    $speaker.SetOutputToNull()
    [Convert]::ToBase64String($stream.ToArray())
    $speaker.Dispose()
    $stream.Dispose()
    """
    r = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", code],
        env=dict(os.environ, VOXPILOT_SYNTH_TEXT=text),
        capture_output=True,
        timeout=30,
        check=True,
    )
    data = base64.b64decode(r.stdout.strip(), validate=True)
    if len(data) < 640 or len(data) % 2:
        raise RuntimeError("Invalid synthetic PCM")
    return data
