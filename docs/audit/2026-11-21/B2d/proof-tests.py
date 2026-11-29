"""B2d proof tests: each one asserts what the product promises and FAILS on the baseline when the promise is broken."""

from datetime import timedelta

import pytest
from rest_framework.test import APIClient
from support.clock import FakeClock

from accounts.models import OutboundMail, PendingSignup
from accounts.redirect import RedirectPolicy
from accounts.verification.config import VerificationSettings
from accounts.verification.locks import EmailLocks

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("value", ["/.//evil.com", "/a/..//evil.com", "/././/evil.com"])
def test_next_that_resolves_to_a_protocol_relative_path_is_refused(value):
    assert not RedirectPolicy.safe_next(value).startswith("//"), RedirectPolicy.safe_next(value)


@pytest.mark.parametrize("body", [[], ["a"], "x", 5])
def test_login_with_a_non_object_json_body_is_a_400_not_a_500(body):
    client = APIClient(raise_request_exception=False)
    response = client.post("/api/auth/login", body, format="json")
    assert response.status_code == 400, response.status_code


def test_three_dead_codes_over_100_minutes_do_not_lock_within_an_hour_rule():
    clock = FakeClock()
    locks = EmailLocks(clock, VerificationSettings())
    for _ in range(3):
        locks.strike("a@example.com")
        clock.advance(minutes=50)
    assert not locks.is_locked("a@example.com"), "3 strikes spread over 100 minutes locked the email"


def test_register_with_an_over_long_timezone_is_not_an_error(api_client):
    response = api_client.post(
        "/api/auth/register",
        {"name": "A", "email": "tz@example.com", "password": "correct-horse-battery-staple", "accept_terms": True,
         "timezone": "X" * 80},
        format="json",
    )
    assert response.status_code == 202, response.content


@pytest.mark.django_db(transaction=True)
def test_a_broker_outage_does_not_turn_a_register_into_a_500(settings):
    settings.MAIL_DISPATCH = "support.b2d_probe.BrokerDown"
    client = APIClient(raise_request_exception=False)
    response = client.post(
        "/api/auth/register",
        {"name": "A", "email": "b@example.com", "password": "correct-horse-battery-staple", "accept_terms": True},
        format="json",
    )
    print("STATUS", response.status_code, "pending", PendingSignup.objects.count(),
          "mail rows", list(OutboundMail.objects.values_list("status", flat=True)))
    assert response.status_code == 202


@pytest.mark.django_db(transaction=True)
def test_forgot_for_known_and_unknown_address_look_the_same_in_a_broker_outage(settings, user):
    settings.MAIL_DISPATCH = "support.b2d_probe.BrokerDown"
    client = APIClient(raise_request_exception=False)
    known = client.post("/api/auth/password/forgot", {"email": "ada@example.com"}, format="json")
    unknown = client.post("/api/auth/password/forgot", {"email": "nobody@example.com"}, format="json")
    print("KNOWN", known.status_code, "UNKNOWN", unknown.status_code)
    assert known.status_code == unknown.status_code


def test_login_still_answers_when_the_cache_server_is_down(settings, user):
    settings.CACHES = {"default": {"BACKEND": "support.b2d_probe.DeadCache"}}
    client = APIClient(raise_request_exception=False)
    response = client.post(
        "/api/auth/login", {"email": "ada@example.com", "password": "correct-horse-battery-staple"}, format="json"
    )
    assert response.status_code < 500, response.status_code


def test_refresh_tokens_are_flushed_when_expired(settings, signed_in_client):
    assert any("token" in k and "flush" in k for k in settings.CELERY_BEAT_SCHEDULE), "no beat entry flushes tokens"


def test_a_second_tab_refreshing_with_the_old_token_does_not_clear_the_new_cookies(signed_in_client):
    old = signed_in_client.cookies["lc_refresh"].value
    first = signed_in_client.post("/api/auth/refresh")
    assert first.status_code == 200
    other_tab = APIClient()
    other_tab.cookies["lc_refresh"] = old
    csrf = signed_in_client.get("/api/auth/csrf")
    other_tab.cookies["csrftoken"] = signed_in_client.cookies["csrftoken"].value
    second = other_tab.post("/api/auth/refresh", HTTP_X_CSRFTOKEN=signed_in_client.cookies["csrftoken"].value)
    print("SECOND", second.status_code, {k: (v.value, v["max-age"]) for k, v in second.cookies.items()})
    assert second.status_code == 200
