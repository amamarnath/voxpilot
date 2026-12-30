"""Safe voice readback helpers; a voice turn never directly commits."""

from .interruptions import VoiceGate


class VoiceTurns:
    def __init__(self):
        self.gate = VoiceGate()

    def readback(self, epoch, state):
        self.gate.start(epoch, state["version"])
        return {"text": state["reply"], "language": state["language"], "version": state["version"]}

    def acknowledge(self, epoch, version):
        return self.gate.acknowledge(epoch, version)

    def speech_start(self, epoch, version, new_epoch):
        ready = self.gate.can_confirm(epoch, version)
        self.gate.interrupt(new_epoch)
        return ready
