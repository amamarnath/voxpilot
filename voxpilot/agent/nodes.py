from dataclasses import asdict

from voxpilot.language import Command, parse
from voxpilot.policy.confirmations import choose
from voxpilot.tools import availability, bookings, staff

from .contracts import Intent
from .providers import ProviderUnavailable


def plan(provider, raw):
    # Known deterministic phrases never consume a remote inference call.
    direct = parse(raw)
    if direct.action != "unknown":
        candidate = Intent(
            intent=direct.action, language=direct.lang, slot=direct.slot, needs_clarification=False
        )
    else:
        try:
            candidate = Intent.model_validate(provider.interpret(raw))
        except (ProviderUnavailable, ValueError, TypeError):
            candidate = Intent(
                intent="unknown", language=direct.lang, slot=None, needs_clarification=True
            )
    cmd = choose(raw, candidate)
    return {"candidate": candidate.model_dump(), "command": asdict(cmd)}


def execute(desk, context, state, route):
    command = Command(**state["command"])
    if route == "propose":
        availability.check_slots(desk, context.call_id, command.slot)
    if route == "staff":
        result = staff.pause(desk, context, command)
    else:
        result = bookings.apply(desk, context, command)
    return {"result": result, "route": route}
