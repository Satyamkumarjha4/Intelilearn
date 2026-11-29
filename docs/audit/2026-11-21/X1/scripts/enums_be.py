import json
from lessons.stages import Stage, Route, Entry, Intent, Origin, LevelSource, MaterialKind, FollowupLevel, OfferedSheet
from lessons.models import GraphRun, TestSubmission, QuizAttempt
from quizzes.stages import QuizStage
out = {}
def ch(c): return sorted(v for v, _ in c.choices)
out["Stage"] = ch(Stage); out["Route"] = ch(Route); out["Entry"] = ch(Entry); out["Intent"] = ch(Intent); out["Origin"] = ch(Origin)
out["LevelSource"] = ch(LevelSource); out["MaterialKind"] = ch(MaterialKind); out["FollowupLevel"] = ch(FollowupLevel); out["OfferedSheet"] = ch(OfferedSheet)
out["RunStatus"] = ch(GraphRun.Status); out["RunTrigger"] = ch(GraphRun.Trigger); out["ConsoleGraph"] = ch(GraphRun.Graph)
out["AttemptStatus"] = ch(TestSubmission.Status); out["QuizStage"] = ch(QuizStage)
try:
    from quizzes.models import Quiz
    out["QuizSourceType"] = ch(Quiz.SourceType)
except Exception as e: out["QuizSourceType"] = str(e)
from graph.levels import LevelScheme
try:
    from graph.schemas.diagnostic import BANDS
    out["Band"] = sorted(BANDS)
except Exception as e: out["Band"] = str(e)
try:
    from graph.questions.types import QuestionTypes
except Exception: pass
from llm_registry.models import ModelCall
out["CallStatus"] = ch(ModelCall.Status)
from console.models import AuditEntry
print(json.dumps(out))
