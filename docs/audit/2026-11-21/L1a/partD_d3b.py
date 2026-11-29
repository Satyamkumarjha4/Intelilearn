"""L1a Part D (mock only): four-layer chains [K keyless, A, B, C] on the fake LLM; layer order, retries, LLM-01 path,
breaker. Run: docker compose ... exec -T backend python manage.py shell < this file. Prints JSON lines."""
import json, time
import httpx
from django.core.cache import cache
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool
from llm_registry.gateway import Gateway, AllModelsFailed
from llm_registry.models import Provider, LLMModel, NodeConfig, NodeModelBinding, ModelCall
from llm_registry.resolver import RegistryResolver
from graph import schemas as S
from quizzes.traits import TopicTraitsJudgement
from onboarding.schemas import TopicSuggestions

CTRL = "http://fake-llm.lan:9000/_control/"
def fail(mode, schema="*", times=1): httpx.post(CTRL + "fail", json={"mode": mode, "schema": schema, "times": times}).raise_for_status()
def reset(): httpx.post(CTRL + "reset", json={}).raise_for_status()

base = Provider.objects.get(key="fake"); model0 = LLMModel.objects.get(provider=base)
def clone_provider(key, env):
    p, _ = Provider.objects.get_or_create(key=key, defaults=dict(kind=base.kind, api_key_env=env, base_url=base.base_url, is_enabled=True))
    m = LLMModel.objects.filter(provider=p).first()
    if not m:
        m = LLMModel.objects.get(pk=model0.pk); m.pk = None; m.provider = p; m.name = f"fake-model-{key}"; m.label = f"Fake {key}"; m.save()
    return m
layers = {"K": clone_provider("fakek", "L1A_ABSENT_KEY"), "A": clone_provider("fakea", "FAKE_LLM_API_KEY"),
          "B": clone_provider("fakeb", "FAKE_LLM_API_KEY"), "C": clone_provider("fakec", "FAKE_LLM_API_KEY")}
for node in NodeConfig.objects.all():
    old = list(node.bindings.all()); overrides = old[0].params_override if old else {}
    node.bindings.all().delete()
    for prio, key in enumerate("KABC"):
        b = NodeModelBinding(node=node, model=layers[key], priority=prio, max_retries=2, params_override=overrides)
        b.save()
NodeConfig.objects.update(is_enabled=True)
RegistryResolver().invalidate()
snap = RegistryResolver().snapshot()
print(json.dumps({"event": "chains", "diagnostic.generate": [m.label for m in snap.node("diagnostic.generate").chain]}))

@tool
def search_images(query: str) -> str:
    """Search openly licensed images."""
    return "[]"

SCHEMA = {"diagnostic.generate": S.DiagnosticBundle, "diagnostic.review": S.QuizReview, "learner.assess": S.LearnerAssessment,
  "prerequisites.plan": S.PrerequisiteList, "study.generate": S.CheatSheet, "lesson.plan": S.LessonPlan, "page.generate": S.PageContent,
  "test.generate": S.QuestionBatch, "interactive.plan": S.InteractivePlan, "media.search": None, "media.verify": S.MediaVerdict,
  "interactive.generate": S.InteractiveComponent, "alignment.judge": S.AlignmentReport, "page.compile": None, "code.repair": None,
  "runtime.repair": None, "test.grade": S.GradeReport, "topic.traits": TopicTraitsJudgement, "onboarding.suggest_topics": TopicSuggestions}
MSG = [SystemMessage("synthetic audit probe"), HumanMessage("Topic: \"Photosynthesis\". Reply.")]
gw = Gateway(sleep=lambda s: None)

def run(node, label):
    last = ModelCall.objects.order_by("-id").values_list("id", flat=True).first() or 0
    out = {"event": label, "node": node}
    try:
        kw = {"schema": SCHEMA[node]} if SCHEMA[node] else ({"tools": [search_images]} if node == "media.search" else {})
        r = gw.invoke(node, MSG, snapshot=RegistryResolver().snapshot(), **kw)
        out["answered_by"] = r.model.label; out["fallback_index"] = r.fallback_index
    except AllModelsFailed as e:
        out["all_failed"] = str(e)[:300]
    out["rows"] = [f"{c.provider_key}:{c.attempt}:{c.status}" for c in ModelCall.objects.filter(id__gt=last).order_by("id")]
    print(json.dumps(out)); return out

cache.delete_many([f"llm_registry:breaker:{k}:{p}" for k in ("open", "count") for p in ("fakea", "fakeb", "fakec", "fakek")])
reset(); fail("rate_limit", "*", 6); run("topic.traits", "D3b-two-layers-down")
reset(); fail("rate_limit", "*", 6); run("diagnostic.generate", "D3c-two-layers-down")
reset()
