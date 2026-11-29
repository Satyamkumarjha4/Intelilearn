import pytest
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db
PW = "correct-horse-battery-staple"


def test_xff_garbage_register():
    r = APIClient(raise_request_exception=False).post(
        "/api/auth/register", {"name": "A", "email": "x1@example.com", "password": PW, "accept_terms": True},
        format="json", HTTP_X_FORWARDED_FOR="not-an-ip")
    print("XFF register", r.status_code)
    assert r.status_code == 202


def test_xff_garbage_login_unverified():
    from accounts.models import User
    User.objects.create_user("ada@example.com", password=PW, name="Ada")  # unverified
    r = APIClient(raise_request_exception=False).post(
        "/api/auth/login", {"email": "ada@example.com", "password": PW}, format="json", HTTP_X_FORWARDED_FOR="not-an-ip")
    print("XFF login unverified", r.status_code)
    assert r.status_code == 403


def test_xff_garbage_wrong_code_event():
    r = APIClient(raise_request_exception=False).post(
        "/api/auth/verify", {"email": "a@example.com", "code": "123456", "purpose": "signup"}, format="json",
        HTTP_X_FORWARDED_FOR="not-an-ip")
    print("XFF verify", r.status_code)
    assert r.status_code == 400


def test_admin_add_user_by_post(admin_client):
    from django.urls import reverse
    from accounts.models import User
    r = admin_client.post(reverse("admin:accounts_user_add"), {"email": "Added@Example.com", "name": "Added",
                          "password1": PW, "password2": PW})
    made = User.objects.filter(email="Added@Example.com").first()
    print("ADMIN add", r.status_code, made and (made.email_canonical, made.is_email_verified))
    assert made is not None
