import os, sys, json
sys.path.insert(0, os.getcwd())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
os.environ["GEMINI_API_KEY"] = ""; os.environ["GROQ_API_KEY"] = ""; os.environ["LLM_TRACING"] = "none"
import django; django.setup()
from graph.prompts import DiagnosticPrompt, DiagnosticReviewPrompt, GradeTestPrompt, AssessLearnerPrompt, PlanPrerequisitesPrompt
from quizzes.traits import TopicTraitsPrompt, TopicTraitsJudgement
from onboarding.prompts import SuggestTopicsPrompt
from graph.schemas import DiagnosticBundle, GradeReport, QuizReview
settings = {"diagnostic_questions_per_band": 2, "prerequisite_question_count": 5}
for topic, lang in [("Fractions and decimals", "en"), ("जल चक्र", "hi")]:
    prof = {"education_level": "school", "grade_or_year": "Class 7", "preferred_language": lang, "goal": "exam"}
    msgs = DiagnosticPrompt().messages({"topic": topic, "settings": settings, "profile": prof})
    s, u = msgs[0].content, msgs[1].content
    schema = json.dumps(DiagnosticBundle.model_json_schema())
    print(topic, "system chars", len(s), "user chars", len(u), "schema chars", len(schema))
print("grade schema chars", len(json.dumps(GradeReport.model_json_schema())))
g = GradeTestPrompt().messages({"topic": "Binary search", "profile": {"preferred_language": "en"}, "items": [{"id": "q1", "type": "short_answer", "marks": 3, "question": "Why does binary search need a sorted array?", "answer": "x", "model_answer": "Because each comparison discards half the array only if the order tells which half cannot hold the target.", "criteria": [{"text": "States that the order of the elements is what makes discarding half possible", "marks": 2}, {"text": "Mentions comparing with the middle element", "marks": 1}]}]})
print("grade system", len(g[0].content), "user", len(g[1].content))
t = TopicTraitsPrompt().messages({"topic": "Fractions and decimals"})
print("traits", len(t[0].content) + len(t[1].content), "schema", len(json.dumps(TopicTraitsJudgement.model_json_schema())))
print(msgs[0].content[:4000])
