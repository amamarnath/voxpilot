"""FastAPI routes for Dual-Mode (Personal Use & Business) workflows."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from voxpilot.dual_mode import FICTIONAL_SHOPS, check_shop_availability

router = APIRouter(prefix="/v1/dual", tags=["dual-mode"])


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class PreCheckBody(StrictModel):
    shop_id: str = Field(min_length=1, max_length=64)
    requested_iso: str = Field(min_length=16, max_length=32)
    contact_permission: bool = False
    web_search_enabled: bool = True


class PersonalCallBody(StrictModel):
    shop_id: str = Field(min_length=1, max_length=64)
    requested_iso: str = Field(min_length=16, max_length=32)
    customer_name: str = Field(min_length=1, max_length=64)
    call_permission: bool = False
    contact_permission: bool = False


class AlertBody(StrictModel):
    mode: Literal["personal", "business"] = "personal"
    title: str = Field(min_length=1, max_length=160)
    notify_at: str = Field(min_length=1, max_length=32)
    channel: Literal["in_app", "browser_notification", "owner_dashboard"] = "in_app"


class BusinessSyncBody(StrictModel):
    customer_name: str = Field(min_length=1, max_length=64)
    customer_phone: str = Field(min_length=5, max_length=32)
    slot_iso: str = Field(min_length=16, max_length=32)
    service: str = Field(default="Standard Bike Service", min_length=1, max_length=64)


@router.get("/shops")
def list_shops():
    return {"items": list(FICTIONAL_SHOPS.values())}


@router.post("/personal/check")
def personal_check(body: PreCheckBody):
    return check_shop_availability(
        body.shop_id,
        body.requested_iso,
        contact_permission=body.contact_permission,
        web_search_enabled=body.web_search_enabled,
    ).to_dict()


@router.post("/personal/call")
def personal_call(body: PersonalCallBody, request: Request):
    return request.app.state.dual.place_personal_call(
        shop_id=body.shop_id,
        requested_iso=body.requested_iso,
        customer_name=body.customer_name,
        call_permission=body.call_permission,
        contact_permission=body.contact_permission,
    )


@router.get("/alerts")
def list_alerts(request: Request):
    return {"items": request.app.state.dual.alerts}


@router.post("/alerts", status_code=201)
def create_alert(body: AlertBody, request: Request):
    return request.app.state.dual.add_alert(
        mode=body.mode, title=body.title, notify_at=body.notify_at, channel=body.channel
    )


@router.post("/business/sync")
def business_sync(body: BusinessSyncBody, request: Request):
    ok, result = request.app.state.dual.sync_business_appointment(
        customer_name=body.customer_name,
        customer_phone=body.customer_phone,
        slot_iso=body.slot_iso,
        service=body.service,
    )
    if not ok:
        return JSONResponse(result, status_code=409)
    return result


@router.get("/business/outbox")
def business_outbox(request: Request):
    dual = request.app.state.dual
    return {"whatsapp_outbox": dual.whatsapp_outbox, "alerts": dual.alerts}
