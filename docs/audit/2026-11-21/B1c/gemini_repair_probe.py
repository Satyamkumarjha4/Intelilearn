"""B1c scratch (read-only, no network): the real Gateway with the real ChatGoogleGenerativeAI client behind an
httpx.MockTransport (client_args={"transport": ...}). Same scripted replies as the Groq probe."""
src = open('/home/satyamkumarjha/WebDev/Lesson Crafter/docs/audit/2026-11-21/B1c/groq_repair_probe.py').read().split('def completion(content):')[0]
exec(src)
from langchain_google_genai import ChatGoogleGenerativeAI


def gemini_reply(text, finish="STOP"):
    return {"candidates": [{"content": {"parts": [{"text": text}], "role": "model"}, "finishReason": finish, "index": 0}],
            "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5, "totalTokenCount": 15},
            "modelVersion": "gemini-test"}


def run(first_text, finish="STOP"):
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        if len(seen) == 1:
            return httpx.Response(200, json=gemini_reply(first_text, finish))
        return httpx.Response(200, json=gemini_reply('{"value": 7}'))

    chat = ChatGoogleGenerativeAI(model="gemini-test", google_api_key="test-key-not-real", max_retries=0,
                                  client_args={"transport": httpx.MockTransport(handler)})
    model = ResolvedModel(provider_key="gemini", provider_kind="google_genai", model_name="gemini-test", params={},
                          reasoning={}, reasoning_effort="none", structured_output_method="json_schema",
                          api_key_env="", base_url="", max_retries=0)
    node = ResolvedNode("learner.assess", True, "structured", 2, None, 30, [model])
    snapshot = RegistrySnapshot({"learner.assess": asdict(node)})

    class Recorder:
        def __init__(self):
            self.rows = []
        def record(self, **f):
            self.rows.append((f["attempt"], str(f["status"])))
            return None

    class NoLimit:
        def acquire(self, limits):
            return 0

    rec = Recorder()
    gw = Gateway(lambda m, t: chat, sleep=lambda s: None, limiter=NoLimit(), recorder=rec)
    try:
        out = gw.invoke("learner.assess", [HumanMessage("hi")], snapshot=snapshot, schema=Answer).output
    except AllModelsFailed as exc:
        out = f"AllModelsFailed: {str(exc)[:140]}"
    return {"http_calls": len(seen), "logged": rec.rows, "result": out}


print("A) truncated JSON, MAX_TOKENS ", run('{"value": 7', finish="MAX_TOKENS"))
print("C) prose, not JSON            ", run("Sorry, I cannot do that."))
print("D) JSON, wrong shape          ", run('{"nope": 1}'))
