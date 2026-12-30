from dataclasses import dataclass
from typing import TypedDict


class GraphState(TypedDict, total=False):
    candidate: dict
    command: dict
    route: str
    result: dict


@dataclass(frozen=True)
class TurnContext:
    call_id: str
    event_id: str
    version: int
    text: str
