# Probe 4: nested checkpointer=None graph whose state holds a (non-allow-listed) dataclass, like MediaState.session.
# Crash the parent after the nested graph; re-run the parent. Does the saved dataclass load back?
import warnings
from dataclasses import dataclass, field
from typing import Any, TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import InMemorySaver

@dataclass
class Session:
    allowed: set = field(default_factory=set)
    seen: dict = field(default_factory=dict)

class Inner(TypedDict, total=False):
    session: Any
    n: int

def a(s): s["session"].seen["u"] = 1; return {"n": 1}
def b(s): return {"n": 2}
ig = StateGraph(Inner); ig.add_node("a", a); ig.add_node("b", b)
ig.add_edge(START, "a"); ig.add_edge("a", "b"); ig.add_edge("b", END)
inner = ig.compile()

class Outer(TypedDict, total=False):
    done: bool
calls = {"o": 0}
def outer(s):
    calls["o"] += 1
    res = inner.invoke({"session": Session({"cc0"})})
    print("  session type:", type(res["session"]).__name__, res["session"])
    if calls["o"] == 1:
        raise RuntimeError("crash")
    return {"done": True}
og = StateGraph(Outer); og.add_node("o", outer); og.add_edge(START, "o"); og.add_edge("o", END)
g = og.compile(checkpointer=InMemorySaver())
cfg = {"configurable": {"thread_id": "t"}}
with warnings.catch_warnings(record=True) as w:
    warnings.simplefilter("always")
    try: g.invoke({}, cfg)
    except RuntimeError: print("crashed")
    try: print(g.invoke(None, cfg))
    except Exception as e: print("rerun error:", type(e).__name__, str(e)[:200])
    print("warnings:", [str(x.message)[:140] for x in w][:3])
