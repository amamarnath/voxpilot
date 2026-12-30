from threading import RLock

from voxpilot.desk import Conflict
from voxpilot.policy.authorization import require_final

from .nodes import execute, plan
from .providers import Rules
from .routing import branch
from .state import TurnContext


class DirectAgent:
    """Offline fallback using exactly the same tested policy and nodes."""

    def __init__(self, desk, provider=None):
        self.desk = desk
        self.provider = provider or Rules()
        self.locks = [RLock() for _ in range(64)]

    def turn(self, call_id, event_id, version, text, *, final=True):
        require_final(final)
        with self.locks[hash(call_id) % len(self.locks)]:
            prior = self.desk.replay(call_id, event_id, version, text)
            if prior is not None:
                return prior
            if self.desk.state(call_id)["version"] != version:
                raise Conflict("Stale turn.")
            ctx = TurnContext(call_id, event_id, version, text)
            state = (
                self.desk.plan_command(text, self.provider)
                if hasattr(self.desk, "plan_command")
                else plan(self.provider, text)
            )
            return execute(self.desk, ctx, state, branch(state))["result"]
