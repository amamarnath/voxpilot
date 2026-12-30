from voxpilot.language import SLOTS


def check_slots(desk, call_id, proposed=None):
    if hasattr(desk, "day_availability") and proposed:
        from voxpilot.calendar import parse_slot

        appt = parse_slot(proposed, desk.center)
        if appt is None:
            return {"slots": [], "timezone": desk.center.timezone}
        return {
            "slots": [
                {"id": r["slot"], "label": r["label"]}
                for r in desk.day_availability(call_id, appt.start.date(), appt.service)
            ],
            "timezone": desk.center.timezone,
        }
    available = desk.available(call_id)
    return {
        "slots": [{"id": slot, "label": SLOTS[slot][0]} for slot in available],
        "timezone": "Asia/Kolkata",
    }
