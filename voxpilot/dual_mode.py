"""Dual-mode (Personal & Business) appointment, pre-call validation, and alert services.

Runs 100% locally for $0 using simulated/sandbox adapters by default, with clean
interfaces for optional Twilio/WhatsApp or live web search integrations.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, time
from threading import Lock
from uuid import uuid4

FICTIONAL_SHOPS: dict[str, dict] = {
    "apex-moto": {
        "id": "apex-moto",
        "name": "Apex Moto Care",
        "phone": "+91-90000-11223",
        "address": "12 MG Road, Bengaluru",
        "hours": {
            "mon": ("09:00", "19:00"),
            "tue": ("09:00", "19:00"),
            "wed": ("09:00", "19:00"),
            "thu": ("09:00", "19:00"),
            "fri": ("09:00", "19:00"),
            "sat": ("09:00", "17:00"),
            "sun": None,  # Sunday holiday
        },
        "busy_slots": {"2027-01-08T10:00"},
    },
    "velox-studio": {
        "id": "velox-studio",
        "name": "Velox Bike Studio",
        "phone": "+91-90000-44556",
        "address": "44 Anna Salai, Chennai",
        "hours": {
            "mon": ("08:30", "18:30"),
            "tue": ("08:30", "18:30"),
            "wed": ("08:30", "18:30"),
            "thu": ("08:30", "18:30"),
            "fri": ("08:30", "18:30"),
            "sat": ("08:30", "14:00"),
            "sun": ("07:00", "10:00"),  # Sunday open until 10:00 AM only
        },
        "busy_slots": {"2027-01-09T09:00"},
    },
}

_WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


@dataclass
class PreCallCheck:
    allowed: bool
    reason: str
    shop_name: str
    shop_phone: str | None
    open_window: str | None
    suggested_times: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def check_shop_availability(
    shop_id: str,
    requested_iso: str,
    *,
    contact_permission: bool,
    web_search_enabled: bool = True,
) -> PreCallCheck:
    """Validate shop hours & holidays *before* placing any outbound call."""
    shop = FICTIONAL_SHOPS.get(shop_id)
    if not shop:
        return PreCallCheck(
            allowed=False,
            reason="Shop not found in directory.",
            shop_name="Unknown",
            shop_phone=None,
            open_window=None,
        )

    dt = datetime.fromisoformat(requested_iso)
    day_key = _WEEKDAYS[dt.weekday()]
    window = shop["hours"].get(day_key)
    phone = shop["phone"] if (contact_permission or web_search_enabled) else None

    if window is None:
        return PreCallCheck(
            allowed=False,
            reason=f"{shop['name']} is closed on {dt.strftime('%A')} (holiday). No call placed.",
            shop_name=shop["name"],
            shop_phone=phone,
            open_window="Closed",
            suggested_times=["Monday 09:00", "Monday 11:00", "Saturday 10:00"],
        )

    open_t = time.fromisoformat(window[0])
    close_t = time.fromisoformat(window[1])
    req_t = dt.time().replace(second=0, microsecond=0)
    if not (open_t <= req_t < close_t):
        return PreCallCheck(
            allowed=False,
            reason=(
                f"{shop['name']} is only open {window[0]}–{window[1]} on {dt.strftime('%A')}. "
                f"Requested {req_t.strftime('%H:%M')} is outside operating hours. No call placed."
            ),
            shop_name=shop["name"],
            shop_phone=phone,
            open_window=f"{window[0]}–{window[1]}",
            suggested_times=[f"{dt.strftime('%A')} {window[0]}", f"{dt.strftime('%A')} 09:00"],
        )

    if not phone:
        return PreCallCheck(
            allowed=False,
            reason="Contact permission or web lookup is required to retrieve the shop phone number.",
            shop_name=shop["name"],
            shop_phone=None,
            open_window=f"{window[0]}–{window[1]}",
        )

    return PreCallCheck(
        allowed=True,
        reason=f"{shop['name']} is open ({window[0]}–{window[1]}). Ready to call.",
        shop_name=shop["name"],
        shop_phone=phone,
        open_window=f"{window[0]}–{window[1]}",
    )


class DualModeStore:
    """Thread-safe in-memory store for simulated calls, alerts, and WhatsApp outbox."""

    def __init__(self) -> None:
        self._lock = Lock()
        self.alerts: list[dict] = []
        self.whatsapp_outbox: list[dict] = []
        self.business_bookings: set[str] = set()  # slot keys like "2027-01-08T10:00"

    def place_personal_call(
        self,
        *,
        shop_id: str,
        requested_iso: str,
        customer_name: str,
        call_permission: bool,
        contact_permission: bool,
    ) -> dict:
        if not call_permission:
            return {
                "status": "PERMISSION_REQUIRED",
                "message": "Explicit permission is required before calling the shop owner.",
                "booked": False,
            }
        pre = check_shop_availability(
            shop_id, requested_iso, contact_permission=contact_permission, web_search_enabled=True
        )
        if not pre.allowed:
            return {
                "status": "BLOCKED_PRECHECK",
                "message": pre.reason,
                "suggested_times": pre.suggested_times,
                "booked": False,
            }

        shop = FICTIONAL_SHOPS[shop_id]
        slot_key = requested_iso[:16]
        if slot_key in shop["busy_slots"]:
            return {
                "status": "SLOT_UNAVAILABLE",
                "message": f"{shop['name']} said {slot_key} is already taken. Please pick another time.",
                "suggested_times": ["11:00", "14:00", "16:00"],
                "booked": False,
            }

        return {
            "status": "BOOKED",
            "message": f"Appointment confirmed with {shop['name']} ({shop['phone']}) for {customer_name} at {slot_key}.",
            "shop_name": shop["name"],
            "slot": slot_key,
            "booked": True,
            "ask_alert": True,
        }

    def add_alert(self, *, mode: str, title: str, notify_at: str, channel: str = "in_app") -> dict:
        alert = {
            "id": uuid4().hex[:12],
            "mode": mode,
            "title": title,
            "notify_at": notify_at,
            "channel": channel,
            "status": "scheduled",
        }
        with self._lock:
            self.alerts.insert(0, alert)
        return alert

    def sync_business_appointment(
        self,
        *,
        customer_name: str,
        customer_phone: str,
        slot_iso: str,
        service: str = "Standard Bike Service",
    ) -> tuple[bool, dict]:
        slot_key = slot_iso[:16]
        with self._lock:
            if slot_key in self.business_bookings:
                return False, {
                    "status": "CONFLICT",
                    "message": f"Double-booking prevented: {slot_key} is already assigned to another customer.",
                }
            self.business_bookings.add(slot_key)

        msg = {
            "id": uuid4().hex[:12],
            "to": customer_phone,
            "channel": "whatsapp_sandbox",
            "body": (
                f"Hi {customer_name}, reminder for your {service} on {slot_key}. "
                "Reply YES to confirm or RESCHEDULE if needed."
            ),
            "status": "queued",
        }
        with self._lock:
            self.whatsapp_outbox.insert(0, msg)

        owner_alert = self.add_alert(
            mode="business",
            title=f"Upcoming: {customer_name} ({service}) at {slot_key}",
            notify_at=slot_key,
            channel="owner_dashboard",
        )
        return True, {
            "status": "SYNCED",
            "slot": slot_key,
            "whatsapp_reminder": msg,
            "owner_alert": owner_alert,
        }
