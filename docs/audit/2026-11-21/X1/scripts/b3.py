import json, sys
sys.path.insert(0, ".")
from p import call
L = "7cd350d2-a12d-4dd7-9aee-f0ca35ceb07e"; Q = "7090332d-8e5c-4ce0-a7e4-861de9d7724d"
def c(persona, m, path, save, body=None, **kw):
    r = call(persona, m, path, body, save=save, quiet=True, **kw)
    print(r.status_code, persona, m, path[:90], r.text[:230].replace("\n"," "), "RA="+r.headers.get("Retry-After","") if r.headers.get("Retry-After") else "")
    return r
c("history","GET","/api/lessons/","err-trailing-slash")
c("history","GET","/api/nonexistent","err-unknown-route")
c("history","POST","/api/lessons",  "err-csrf-missing", {"topic":"x"}, nocsrf=True)
c("history","GET",f"/api/lessons/{L}","wrong-user-lesson-get") if False else None
# wrong user: new-learner reads history's lesson
c("new-learner","GET",f"/api/lessons/{L}","err-wronguser-lesson")
c("new-learner","DELETE",f"/api/lessons/{L}","err-wronguser-lesson-delete")
c("new-learner","GET",f"/api/lessons/{L}/document","err-wronguser-document")
c("new-learner","GET",f"/api/lessons/{L}/test/attempts","err-wronguser-attempts")
c("new-learner","GET",f"/api/quick-quizzes/{Q}","err-wronguser-quiz")
c("new-learner","GET",f"/api/credits/retry-quote?lesson={L}","err-wronguser-retry-quote")
c("history","GET","/api/lessons/not-a-uuid","err-lesson-badid")
c("history","GET","/api/lessons/00000000-0000-0000-0000-000000000000","err-lesson-missing")
c("history","GET","/api/runs/00000000-0000-0000-0000-000000000000","err-run-missing")
c("history","GET","/api/payments/orders/00000000-0000-0000-0000-000000000000","err-order-missing")
c("history","GET","/api/payments/orders/abc","err-order-badid")
# invalid input
c("history","POST","/api/lessons","err-lesson-create-empty",{})
c("history","POST","/api/lessons","err-lesson-create-badtopic",{"topic":"a"})
c("history","POST","/api/lessons","err-lesson-create-badentry",{"topic":"Algebra","entry":"bogus"})
c("history","POST","/api/lessons","err-lesson-create-badbody",None)
c("history","POST","/api/credits/quote","err-quote-bad",{"action":"nope","size":{}})
c("history","POST","/api/quick-quizzes","err-quiz-create-empty",{})
c("history","PUT","/api/profile","err-profile-put-empty",{})
c("history","PATCH","/api/profile","err-profile-patch-bad",{"education_level":"nope"})
