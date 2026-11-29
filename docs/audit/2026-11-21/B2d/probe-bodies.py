import pytest
from rest_framework.test import APIClient
pytestmark = pytest.mark.django_db


def test_login_list_body():
    r = APIClient(raise_request_exception=False).post("/api/auth/login", [], format="json")
    print("LOGIN list", r.status_code)
    for path, body in [("/api/auth/register", []), ("/api/auth/verify", []), ("/api/auth/verify/resend", []), ("/api/auth/password/forgot", []), ("/api/auth/password/reset", [])]:
        rr = APIClient(raise_request_exception=False).post(path, body, format="json")
        print(path, rr.status_code)
