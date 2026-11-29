"""B2c scratch (offline): what a layer set to structured_mode "off" (LangChain method json_mode) puts on the wire for
Groq and the OpenAI-compatible client: is the schema sent, and is the word JSON in the messages."""
import json, os, sys
sys.path.insert(0, "/app")
import django
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()
import httpx
from langchain_core.messages import HumanMessage
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

class Answer(BaseModel):
    value: int
    note: str

seen = []
def handler(request):
    seen.append(json.loads(request.content))
    return httpx.Response(400, json={"error": {"message": "stop", "type": "x", "code": "x"}})
http = httpx.Client(transport=httpx.MockTransport(handler))
for name, chat in [("groq", ChatGroq(model="m", api_key="k-not-real", max_retries=0, http_client=http)),
                   ("openai_compatible", ChatOpenAI(model="m", api_key="k-not-real", max_retries=0, base_url="http://fake.lan/v1", http_client=http))]:
    seen.clear()
    try:
        chat.with_structured_output(Answer, method="json_mode", include_raw=True).invoke([HumanMessage("Assess the learner.")])
    except Exception:
        pass
    body = seen[0]
    print(name, "response_format =", body.get("response_format"), "| messages =", json.dumps(body["messages"]),
          "| schema on the wire:", "value" in json.dumps(body))
