"""Voice readback state is separate from the durable booking revision."""

from dataclasses import dataclass


@dataclass
class VoiceGate:
    epoch: int = 0
    version: int | None = None
    readback_done: bool = False
    interrupted: bool = False

    def start(self, epoch, version):
        self.epoch, self.version = epoch, version
        self.readback_done = False
        self.interrupted = False

    def acknowledge(self, epoch, version):
        if epoch != self.epoch or version != self.version or self.interrupted:
            return False
        self.readback_done = True
        return True

    def can_confirm(self, epoch, version):
        return (
            self.readback_done
            and not self.interrupted
            and epoch == self.epoch
            and version == self.version
        )

    def interrupt(self, new_epoch):
        self.epoch = new_epoch
        self.readback_done = False
        self.interrupted = True
