exec(open('/home/satyamkumarjha/WebDev/Lesson Crafter/docs/audit/2026-11-21/B1c/groq_repair_probe.py').read().split('print("A)')[0])
print("C) 200 prose, not JSON   ", run(httpx.Response(200, json=completion("Sorry, I cannot do that."))))
print("D) 200 JSON, wrong shape ", run(httpx.Response(200, json=completion('{"nope": 1}'))))
