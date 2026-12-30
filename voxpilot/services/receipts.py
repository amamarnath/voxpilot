def recover(desk, call_id, event_id, version, text):
    return desk.replay(call_id, event_id, version, text)
