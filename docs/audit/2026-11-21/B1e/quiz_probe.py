import os, sys
sys.modules.setdefault("pytest", type(sys)("pytest"))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
import django
django.setup()
from rest_framework import exceptions
from quizzes.serializers import QuizCreateSerializer
from core.exceptions import api_exception_handler
s = QuizCreateSerializer(data={"source": {"type": "topic", "topic": "a"}, "num_questions": 10, "types": ["mcq"], "level": {"mode": "self_rating", "rating": 3}})
try:
    s.is_valid(raise_exception=True)
except exceptions.ValidationError as e:
    print(api_exception_handler(e, {}).data)
