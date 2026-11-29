# Probe 3: the same nested checkpointer=None graph invoked twice inside ONE parent node with different inputs.
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import InMemorySaver

class Inner(TypedDict, total=False):
    x: int
    y: int

def inner_a(s): return {"y": s["x"] * 10}
ig = StateGraph(Inner); ig.add_node("a", inner_a); ig.add_edge(START, "a"); ig.add_edge("a", END)
inner = ig.compile()

class Outer(TypedDict, total=False):
    out: list

def outer(s):
    first = inner.invoke({"x": 1})["y"]
    second = inner.invoke({"x": 2})["y"]
    return {"out": [first, second]}

og = StateGraph(Outer); og.add_node("o", outer); og.add_edge(START, "o"); og.add_edge("o", END)
g = og.compile(checkpointer=InMemorySaver())
print(g.invoke({}, {"configurable": {"thread_id": "t1"}}))   # expected [10, 20]
