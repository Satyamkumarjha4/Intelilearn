"""Does a JSON request body have a size cap on the lessons API? DRF's own parser, in this process only: no server, no
database, no network. Run with the backend venv's python and `-I` from any directory other than the project's:
    cd /tmp && backend/.venv/bin/python -I docs/audit/2026-11-21/B3d/body_cap_probe.py
Result recorded in body_cap_probe.out: 1 MB parses, 5 MB is refused by Django's DATA_UPLOAD_MAX_MEMORY_SIZE (2.5 MB),
because DRF 3.18's `Request._parse` reads `self.body` for the JSON parser."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()
from django.conf import settings  # noqa: E402
from django.core.exceptions import RequestDataTooBig  # noqa: E402
from rest_framework.permissions import AllowAny  # noqa: E402
from rest_framework.response import Response  # noqa: E402
from rest_framework.test import APIRequestFactory  # noqa: E402
from rest_framework.views import APIView  # noqa: E402

print("DATA_UPLOAD_MAX_MEMORY_SIZE =", settings.DATA_UPLOAD_MAX_MEMORY_SIZE)


class Echo(APIView):
    authentication_classes, permission_classes = [], [AllowAny]

    def put(self, request):
        return Response({"chars": len(request.data["answer"])})


for megabytes in (1, 5):
    request = APIRequestFactory().put("/x", {"answer": "a" * (megabytes * 1024 * 1024)}, format="json")
    try:
        response = Echo.as_view()(request)
        print(f"{megabytes} MB JSON body -> HTTP {response.status_code}, {response.data['chars']:,} chars parsed")
    except RequestDataTooBig as exc:
        print(f"{megabytes} MB JSON body -> RequestDataTooBig ({exc}); Django answers 400 for this")
