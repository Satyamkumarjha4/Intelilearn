# Ledger oracle: python3 ledger.py <email> [n] -> JSON lines. Runs a Django shell in the socra-x2 backend (read-only).
import json, subprocess, sys
email = sys.argv[1]; n = int(sys.argv[2]) if len(sys.argv) > 2 else 10
code = f'''
import json
from django.db.models import Sum
from accounts.models import User
from credits.models import CreditTransaction as T, CreditHold as H, CreditBucket as B
u = User.objects.get(email={email!r})
buckets = B.objects.filter(user=u).aggregate(s=Sum("amount_remaining"))["s"] or 0
txsum = T.objects.filter(user=u).aggregate(s=Sum("amount"))["s"] or 0
held = list(H.objects.filter(user=u, status="held").values_list("action","amount"))
rows = [dict(id=t.id, type=t.type, amt=t.amount, bal=t.balance_after, action=t.action, subj=t.subject_kind, hold=(t.hold.status if t.hold_id else None)) for t in T.objects.filter(user=u).order_by("-id")[:{n}]]
from lessons.models import Lesson, GraphRun, TestSubmission, StudyMaterial
from quizzes.models import QuickQuiz, QuickQuizAttempt
import collections
holds = collections.Counter(f"{{a}}:{{st}}" for a, st in H.objects.filter(user=u).values_list("action", "status"))
counts = dict(lessons=Lesson.objects.filter(owner=u).count(), runs=dict(collections.Counter(GraphRun.objects.filter(lesson__owner=u).values_list("graph", flat=True))), subs=TestSubmission.objects.filter(lesson__owner=u).count(), mats=StudyMaterial.objects.filter(lesson__owner=u).count(), quizzes=QuickQuiz.objects.filter(owner=u).count(), qattempts=QuickQuizAttempt.objects.filter(quiz__owner=u).count(), holds=dict(holds))
print("LEDGER" + json.dumps(dict(email={email!r}, buckets=buckets, txsum=txsum, consistent=(buckets==txsum), held=held, rows=rows, counts=counts)))
'''
out = subprocess.run(["bash", "/home/satyamkumarjha/WebDev/Lesson Crafter/docs/audit/2026-11-21/X2/scripts/x2c.sh", "exec", "-T", "backend", "python", "manage.py", "shell", "-c", code], capture_output=True, text=True)
for line in out.stdout.splitlines():
    if line.startswith("LEDGER"):
        print(line[6:])
        break
else:
    print(out.stdout[-500:], out.stderr[-500:])
