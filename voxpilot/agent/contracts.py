from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from voxpilot.api.schemas import Language, Slot


class Intent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    intent: Literal["slot", "yes", "no", "cancel", "info", "staff", "unknown"]
    language: Language
    slot: Slot | None
    needs_clarification: bool

    @model_validator(mode="after")
    def matching_slot(self):
        if self.intent == "slot" and self.slot is None:
            raise ValueError("slot required")
        if self.intent != "slot" and self.slot is not None:
            raise ValueError("unexpected slot")
        return self


class CalendarIntent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    intent: Literal["slot", "cancel", "staff", "info", "unknown", "yes", "no"]
    language: Language
    needs_clarification: bool
