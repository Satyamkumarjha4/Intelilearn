"""In-container: dump ModelCall rows, lessons (stage, error, profile at creation not kept: see progress file), served
Quick checks with keys, and the generated bundle (incl. the Basics-check questions) from each run's checkpoint."""
import json, os
from llm_registry.models import ModelCall
from lessons.models import Lesson, Quiz, GraphRun
from lessons.checkpoints import CheckpointerFactory
from lessons.runner import FlowRunner
from graph.registry import GraphRegistry
OUT = os.environ.get("L1A_OUT", "/tmp/l1a_export.json")
calls = list(ModelCall.objects.order_by("id").values())
for c in calls:
    c["created_at"] = c["created_at"].isoformat(); c["cost_usd"] = str(c["cost_usd"]) if c["cost_usd"] is not None else None; c["cost"] = str(c["cost"]) if c["cost"] is not None else None
    for k in ("lesson_id", "run_id", "quiz_id"):
        c[k] = str(c[k]) if c[k] else None
lessons = []
reg = GraphRegistry()
with CheckpointerFactory().saver() as saver:
    for l in Lesson.objects.order_by("created_at"):
        q = Quiz.objects.filter(lesson=l, kind=Quiz.Kind.DIAGNOSTIC).first()
        bundle = None
        run = GraphRun.objects.filter(lesson=l).order_by("created_at").first()
        if run:
            try:
                g = reg.builder(run.graph).build(saver)
                st = g.get_state({"configurable": {"thread_id": FlowRunner.thread_id(run)}}).values
                bundle = st.get("bundle"); assessment = st.get("assessment"); plan = st.get("plan")
            except Exception as e:
                bundle, assessment, plan = {"error": repr(e)[:200]}, None, None
        lessons.append({"id": str(l.id), "topic": l.topic, "stage": l.stage, "error": l.error, "owner": l.owner.email, "created_at": l.created_at.isoformat(),
                        "entry": l.entry, "diagnostic": q.questions if q else None, "bundle": bundle, "assessment": assessment, "plan": plan,
                        "run_id": str(run.id) if run else None})
json.dump({"calls": calls, "lessons": lessons}, open(OUT, "w"), ensure_ascii=False, default=str)
print(f"EXPORT {len(calls)} calls, {len(lessons)} lessons -> {OUT}")
