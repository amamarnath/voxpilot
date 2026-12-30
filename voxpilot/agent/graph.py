"""A compiled LangGraph with redacted checkpoint state and deterministic writes."""

from threading import RLock

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from voxpilot.desk import Conflict
from voxpilot.policy.authorization import require_final

from .nodes import execute, plan
from .providers import Rules
from .routing import branch
from .state import GraphState, TurnContext


class Agent:
    def __init__(self, desk, provider=None, checkpointer=None):
        self.desk = desk
        self.provider = provider or Rules()
        self.locks = [RLock() for _ in range(64)]
        builder = StateGraph(GraphState, context_schema=TurnContext)

        def interpret(_state: GraphState, runtime: Runtime[TurnContext]):
            if hasattr(self.desk, "plan_command"):
                return self.desk.plan_command(runtime.context.text, self.provider)
            return plan(self.provider, runtime.context.text)

        builder.add_node("interpret", interpret)

        def make(route):
            def run(state: GraphState, runtime: Runtime[TurnContext]):
                return execute(self.desk, runtime.context, state, route)

            return run

        routes = ["confirm", "propose", "staff", "clarify"]
        for route in routes:
            builder.add_node(route, make(route))
            builder.add_edge(route, END)
        builder.add_edge(START, "interpret")
        builder.add_conditional_edges("interpret", branch, {r: r for r in routes})
        self.graph = builder.compile(checkpointer=checkpointer or InMemorySaver())

    def turn(self, call_id, event_id, version, text, *, final=True):
        require_final(final)
        with self.locks[hash(call_id) % len(self.locks)]:
            existing = self.desk.replay(call_id, event_id, version, text)
            if existing is not None:
                return existing
            if self.desk.state(call_id)["version"] != version:
                raise Conflict("Stale turn.")
            ctx = TurnContext(call_id, event_id, version, text)
            result = self.graph.invoke(
                {"candidate": {}, "command": {}, "route": "", "result": {}},
                {"configurable": {"thread_id": call_id}},
                context=ctx,
            )
            return result["result"]
