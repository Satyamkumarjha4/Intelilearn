src = open('/home/satyamkumarjha/WebDev/Lesson Crafter/docs/audit/2026-11-21/B1c/groq_repair_probe.py').read().split('print("A)')[0]
src = src.replace("from langchain_groq import ChatGroq", "from langchain_openai import ChatOpenAI")
src = src.replace('chat = ChatGroq(model="openai/gpt-oss-20b", api_key="test-key-not-real", max_retries=0,',
                  'chat = ChatOpenAI(model="fake-model", api_key="test-key-not-real", max_retries=0, base_url="http://fake.lan/v1",')
src = src.replace('provider_kind="groq"', 'provider_kind="openai_compatible"')
exec(src)
print("A) 200 truncated JSON    ", run(httpx.Response(200, json=completion('{"value": 7'))))
print("C) 200 prose, not JSON   ", run(httpx.Response(200, json=completion("Sorry, I cannot do that."))))
print("D) 200 JSON, wrong shape ", run(httpx.Response(200, json=completion('{"nope": 1}'))))
