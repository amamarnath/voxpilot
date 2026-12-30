"""Tests for Dual-Mode (Personal Use & Business) workflows."""

from fastapi.testclient import TestClient

from tests.test_api import ORIGIN
from voxpilot.api.app import create_app


def test_personal_precheck_blocks_sunday_holiday_and_after_hours():
    with TestClient(create_app(), base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        # Sunday 12:00 AM on a Sunday-closed shop
        r1 = c.post(
            "/v1/dual/personal/check",
            json={
                "shop_id": "apex-moto",
                "requested_iso": "2027-01-10T00:00",
                "contact_permission": True,
                "web_search_enabled": True,
            },
        )
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["allowed"] is False
        assert "closed on Sunday" in d1["reason"]

        # Sunday 11:00 AM when Velox closes at 10:00 AM
        r2 = c.post(
            "/v1/dual/personal/check",
            json={
                "shop_id": "velox-studio",
                "requested_iso": "2027-01-10T11:00",
                "contact_permission": True,
                "web_search_enabled": True,
            },
        )
        assert r2.status_code == 200
        d2 = r2.json()
        assert d2["allowed"] is False
        assert "07:00–10:00" in d2["reason"]


def test_personal_call_books_and_creates_alert():
    with TestClient(create_app(), base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        # Without permission -> blocked
        denied = c.post(
            "/v1/dual/personal/call",
            json={
                "shop_id": "apex-moto",
                "requested_iso": "2027-01-08T11:00",
                "customer_name": "Amar",
                "call_permission": False,
                "contact_permission": True,
            },
        )
        assert denied.json()["status"] == "PERMISSION_REQUIRED"

        # With permission on open slot -> booked
        booked = c.post(
            "/v1/dual/personal/call",
            json={
                "shop_id": "apex-moto",
                "requested_iso": "2027-01-08T11:00",
                "customer_name": "Amar",
                "call_permission": True,
                "contact_permission": True,
            },
        )
        assert booked.json()["booked"] is True

        alert = c.post(
            "/v1/dual/alerts",
            json={"mode": "personal", "title": "Apex Moto", "notify_at": "2027-01-08T11:00"},
        )
        assert alert.status_code == 201
        assert len(c.get("/v1/dual/alerts").json()["items"]) == 1


def test_business_sync_queues_whatsapp_and_prevents_double_booking():
    with TestClient(create_app(), base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        payload = {
            "customer_name": "Priya",
            "customer_phone": "+91-98765-43210",
            "slot_iso": "2027-01-08T10:00",
            "service": "Standard Bike Service",
        }
        first = c.post("/v1/dual/business/sync", json=payload)
        assert first.status_code == 200
        assert first.json()["whatsapp_reminder"]["channel"] == "whatsapp_sandbox"

        # Second booking at the exact same slot -> 409 CONFLICT
        second = c.post("/v1/dual/business/sync", json={**payload, "customer_name": "Rahul"})
        assert second.status_code == 409
        assert second.json()["status"] == "CONFLICT"

        outbox = c.get("/v1/dual/business/outbox").json()
        assert len(outbox["whatsapp_outbox"]) == 1
        assert len(outbox["alerts"]) == 1
