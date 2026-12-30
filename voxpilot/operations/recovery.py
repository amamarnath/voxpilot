"""Only recover or retry the same idempotency event."""


def recover_turn(desk, call_id, event_id, version, raw_text):
    return desk.replay(call_id, event_id, version, raw_text)
