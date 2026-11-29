"""B2c scratch (offline): the strict request ChatGroq sends for the REAL output schemas the default seed gives a Groq
layer (diagnostic.generate, learner.assess, prerequisites.plan, test.grade, interactive.plan, ...): is every nested object
closed (additionalProperties false), every property required, and which JSON-schema keywords survive onto the wire?
httpx.MockTransport, no network."""
import json, os, sys
sys.path.insert(0, "/app")
import django
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()
import httpx
from langchain_core.messages import HumanMessage
from langchain_groq import ChatGroq
import graph.schemas as schemas

NODES = {"diagnostic.generate": "DiagnosticBundle", "diagnostic.review": "QuizReview", "learner.assess": "LearnerAssessment",
         "prerequisites.plan": "PrerequisiteList", "lesson.plan": "LessonPlan", "interactive.plan": "InteractivePlan",
         "media.search": None, "test.grade": "GradeReport"}

def walk(node, path, out):
    if isinstance(node, dict):
        if node.get("type") == "object" or "properties" in node:
            props = set(node.get("properties", {}))
            out.append((path, node.get("additionalProperties"), props - set(node.get("required", []))))
        for k, v in node.items():
            walk(v, f"{path}/{k}", out)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            walk(v, f"{path}[{i}]", out)

seen = []
def handler(request):
    seen.append(json.loads(request.content))
    return httpx.Response(400, json={"error": {"message": "stop", "type": "x", "code": "x"}})

chat = ChatGroq(model="openai/gpt-oss-120b", api_key="k-not-real", max_retries=0, http_client=httpx.Client(transport=httpx.MockTransport(handler)))
for node, name in NODES.items():
    if not name:
        continue
    cls = getattr(schemas, name)
    seen.clear()
    try:
        chat.with_structured_output(cls, method="json_schema", include_raw=True, strict=True).invoke([HumanMessage("hi")])
    except Exception:
        pass
    rf = seen[0]["response_format"]["json_schema"]
    objs = []
    walk(rf["schema"], "#", objs)
    unclosed = [p for p, ap, _ in objs if ap is not False]
    optional = [(p, sorted(o)) for p, _, o in objs if o]
    print(f"{node:<22} {name:<20} strict={rf.get('strict')} objects={len(objs)} unclosed={len(unclosed)} optional_props={len(optional)}")
    for p in unclosed[:3]:
        print("    unclosed:", p)
    for p, o in optional[:3]:
        print("    optional:", p, o)
