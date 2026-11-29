import os, sys
sys.path.insert(0, os.getcwd())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
for k in ("GEMINI_API_KEY","GROQ_API_KEY"): os.environ[k] = ""
os.environ["LLM_TRACING"] = "none"
import django; django.setup()
from graph.questions.types import NumericalType
from graph.grading import AnswerGrader
t = NumericalType()
def q(ans, tol, marks=3): return {"id":"n1","type":"numerical","answer":ans,"tolerance":tol,"marks":marks,"answer_expr":str(ans),"decimal_precision":2,"unit":"","concept":"c","difficulty":"difficult","question":"?"}
cases = [
 ("key 3, tol 0", q(3.0,0.0), ["3","3.0","3 steps","3, 4","3 or 4","3;4","3,4,5","3 (or 4)","3/4","3 4 5","between 3 and 5","-3 3","3-4","३","  3  ","+3","3e0","three"]),
 ("key 0.75, tol 0.01", q(0.75,0.01), ["0.75",".75","3/4","75%","0,75","0.749","0.76","0.7"]),
 ("key 1000, tol 0", q(1000.0,0.0), ["1000","1,000","1 000","1,00,000","1e3","10^3","1000.0","१०००"]),
 ("key 100000, tol 0", q(100000.0,0.0), ["100000","1,00,000","100,000","1e5"]),
]
g = AnswerGrader()
for label, question, answers in cases:
    print("==", label)
    for a in answers:
        s = t.score(question, a)
        print(f"  {a!r:22} -> {s.awarded}/{question['marks']}  read={t.number(a)}")
