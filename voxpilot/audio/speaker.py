"""Frame local synthesis and gate every chunk with its playback epoch."""

from .protocol import OUTPUT, Frame


def frames(pcm, epoch):
    for index in range(0, len(pcm), 960):
        payload = pcm[index : index + 960].ljust(960, b"\0")
        yield Frame(OUTPUT, epoch, index // 960, payload)
