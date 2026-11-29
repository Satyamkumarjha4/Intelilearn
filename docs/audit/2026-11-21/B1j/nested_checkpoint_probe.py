# Probe: does a graph compiled with checkpointer=None, invoked inside a node of a parent that HAS a checkpointer,
# get checkpointed too? (graph/nodes/media_agent.py and build.py compile their nested graphs this way.)
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import InMemorySaver

class Inner(TypedDict, total=False):
    blob: str
    n: int

def inner_a(s): return {"blob": "X" * 1000, "n": 1}
def inner_b(s): return {"n": 2}
ig = StateGraph(Inner)
ig.add_node("a", inner_a); ig.add_node("b", inner_b)
ig.add_edge(START, "a"); ig.add_edge("a", "b"); ig.add_edge("b", END)
inner = ig.compile()  # checkpointer=None, like GraphBuilder.build()

class Outer(TypedDict, total=False):
    done: bool

def outer(s):
    inner.invoke({})
    return {"done": True}

og = StateGraph(Outer); og.add_node("o", outer); og.add_edge(START, "o"); og.add_edge("o", END)
saver = InMemorySaver()
outer_graph = og.compile(checkpointer=saver)
outer_graph.invoke({}, {"configurable": {"thread_id": "t1"}})
nss = {}
for tup in saver.list({"configurable": {"thread_id": "t1"}}):
    ns = tup.config["configurable"].get("checkpoint_ns", "")
    nss[ns] = nss.get(ns, 0) + 1
print({ns or "<root>": n for ns, n in nss.items()})
