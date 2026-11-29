import os, sys
sys.modules.setdefault("pytest", type(sys)("pytest"))  # TESTING: locmem cache, no Supabase
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
import django
django.setup()
from django.http import Http404
from django.core.exceptions import PermissionDenied
from rest_framework import exceptions, serializers
from core.exceptions import api_exception_handler

def show(label, exc):
    r = api_exception_handler(exc, {})
    print(label, r.status_code, r.data)

show("Http404:", Http404("No Lesson matches the given query."))
show("Django PermissionDenied:", PermissionDenied())

class Inner(serializers.Serializer):
    a = serializers.IntegerField()
class Outer(serializers.Serializer):
    source = Inner()
    items = Inner(many=True)
s = Outer(data={"source": {}, "items": [{"a": "x"}]})
s.is_valid()
try:
    s.is_valid(raise_exception=True)
except exceptions.ValidationError as e:
    show("nested:", e)
show("list ValidationError:", exceptions.ValidationError(["one", "two"]))
