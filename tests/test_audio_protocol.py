import pytest

from voxpilot.audio.buffers import Frames
from voxpilot.audio.protocol import INPUT, OUTPUT, Frame, ProtocolError
from voxpilot.audio.session import Streams


def test_frame_round_trip():
    for direction, size in [(INPUT, 640), (OUTPUT, 960)]:
        frame = Frame(direction, 123, 7, b"\0" * size)
        assert len(frame.pack()) == size + 12
        assert Frame.unpack(frame.pack(), direction) == frame


@pytest.mark.parametrize("raw", [b"", b"BAD" * 10, b"VP" + bytes(650)])
def test_invalid_frames(raw):
    with pytest.raises(ProtocolError):
        Frame.unpack(raw)


def test_stream_epoch_duplicate_gap_and_reset():
    s = Streams()
    a = s.acquire("call")
    f = lambda e, n: Frame(INPUT, e, n, b"\0" * 640).pack()
    a.accept(f(a.input_epoch, 0))
    a.input_queue.pop()
    for e, n, code in [
        (a.input_epoch, 0, "DUPLICATE_FRAME"),
        (a.input_epoch, 2, "SEQUENCE_GAP"),
        (a.input_epoch + 99, 1, "STALE_EPOCH"),
    ]:
        with pytest.raises(ProtocolError, match=code):
            a.accept(f(e, n))
    a.reset(s.epoch())
    a.accept(f(a.input_epoch, 0))
    a.input_queue.pop()
    assert a.summary() == {"frames": 2, "payload_bytes": 1280, "gaps": 1}
    old = a.input_epoch
    s.release(a)
    b = s.acquire("call")
    assert b.input_epoch != old


def test_queue_capacity():
    q = Frames(25)
    for n in range(25):
        q.push(n)
    with pytest.raises(ProtocolError, match="QUEUE_OVERFLOW"):
        q.push(26)
    assert len(q) == 0
