import json, sys
sys.path.insert(0, ".")
from p import call
asks = {
 "newLesson-diag-lesson": ("lesson.create", {"entry":"diagnostic","intent":"lesson","origin":"direct","covers":"diagnostic"}),
 "newLesson-self-lesson": ("lesson.create", {"entry":"self_rating","intent":"lesson","origin":"direct","covers":"all"}),
 "newLesson-diag-sheets2": ("lesson.create", {"entry":"diagnostic","intent":"sheets","origin":"direct","covers":"diagnostic","sheets":2,"grounding":"quiz"}),
 "newLesson-self-sheets1": ("lesson.create", {"entry":"self_rating","intent":"sheets","origin":"direct","covers":"all","sheets":1,"grounding":"none"}),
 "lessonOnThis": ("lesson.create", {"entry":"diagnostic","intent":"lesson","origin":"recommendation","covers":"diagnostic"}),
 "lessonFromQuiz": ("lesson.create", {"entry":"quiz_result","intent":"lesson","origin":"quiz_result","covers":"all"}),
 "mastery-lesson": ("lesson.continue", {"choice":"lesson","perfect":True}),
 "mastery-sheets": ("lesson.continue", {"choice":"sheets_only","perfect":True,"sheets":2,"grounding":"quiz"}),
 "followup-foundation": ("lesson.followup", {"entry":"followup","intent":"lesson","origin":"followup","covers":"all","followup_level":"foundation"}),
 "testRetake": ("test.retake", {"question_count":10,"attempt_no":2}),
 "sheets-lesson": ("sheet.generate", {"sheets":1,"grounding":"lesson"}),
 "sheets-quiz": ("sheet.generate", {"sheets":2,"grounding":"quiz"}),
 "sheets-none": ("sheet.generate", {"sheets":1,"grounding":"none"}),
 "quiz-topic": ("quiz.create", {"num_questions":10,"source_type":"topic","sources":0,"level_mode":"self_rating"}),
 "quiz-lessons": ("quiz.create", {"num_questions":10,"source_type":"lessons","sources":3,"level_mode":"existing_score"}),
 "quiz-calib": ("quiz.create", {"num_questions":10,"source_type":"topic","sources":0,"level_mode":"calibration"}),
 "quizRetake": ("quiz.retake", {"num_questions":10,"source_type":"topic"}),
 "quizRetake-lessons": ("quiz.retake", {"num_questions":10,"source_type":"lessons"}),
}
for k,(a,s) in asks.items():
    r = call("new-learner","POST","/api/credits/quote",{"action":a,"size":s},save=None,quiet=True)
    j = r.json()
    print(r.status_code, k, (j.get("total"), j.get("due_now"), j.get("later")) if r.status_code==200 else j)
