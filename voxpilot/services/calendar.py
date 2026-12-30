"""Transactional Desk remains authoritative for reservation state."""


def current(desk, call_id):
    return desk.state(call_id)


def available(desk, call_id):
    return desk.available(call_id)
