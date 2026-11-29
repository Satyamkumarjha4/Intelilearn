# Probe 2: a parent node that calls a nested checkpointer=None graph, then crashes. On re-run of the parent from its
# checkpoint (what a Celery redelivery / retry does), does the nested graph run again from the start or skip its
# nodes because it finds its own finished checkpoint?
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import InMemorySaver

calls = {"inner_a": 0, "inner_b": 0, "outer": 0}

class Inner(TypedDict, total=False):
    n: int

def inner_a(s): calls["inner_a"] += 1; return {"n": 1}
def inner_b(s): calls["inner_b"] += 1; return {"n": 2}
ig = StateGraph(Inner)
ig.add_node("a", inner_a); ig.add_node("b", inner_b)
ig.add_edge(START, "a"); ig.add_edge("a", "b"); ig.add_edge("b", END)
inner = ig.compile()

class Outer(TypedDict, total=False):
    done: bool

def outer(s):
    calls["outer"] += 1
    inner.invoke({})
    if calls["outer"] == 1:
        raise RuntimeError("crash after nested graph")
    return {"done": True}

og = StateGraph(Outer); og.add_node("o", outer); og.add_edge(START, "o"); og.add_edge("o", END)
saver = InMemorySaver()
g = og.compile(checkpointer=saver)
cfg = {"configurable": {"thread_id": "t1"}}
try:
    g.invoke({}, cfg)
except RuntimeError as e:
    print("first run:", e, calls)
g.invoke(None, cfg)
print("after re-run:", calls)
