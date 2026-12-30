from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Language = Literal["en", "ta", "mix"]
Slot = Literal["fri10", "fri15", "sat10", "sat15"]
CalendarSlot = Annotated[
    str, StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}~[a-z]{2,20}$")
]
BookingSlot = Slot | CalendarSlot
CallId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
EventId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
Text = Annotated[str, StringConstraints(min_length=1, max_length=240)]
Version = Annotated[int, Field(ge=0, le=1000000)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class CreateCall(Contract):
    preferred_language: Language = "en"
    microphone_mode: Literal["off", "local"] = "off"


class TurnRequest(Contract):
    event_id: EventId
    version: Version
    text: Text


class CallState(Contract):
    call_id: CallId
    version: Version
    code: str
    language: Language
    reply: str
    booking: BookingSlot | None
    pending: BookingSlot | Literal["cancel"] | None
    paused: bool


class Health(Contract):
    status: Literal["ok"] = "ok"
    mode: Literal["simulation"] = "simulation"
    timezone: Literal["Asia/Kolkata"] = "Asia/Kolkata"
