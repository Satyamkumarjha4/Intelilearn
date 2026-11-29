"""B2e proof tests (run in a throwaway worktree from the baseline tag, copied to tests/onboarding/).

- test_b2e_001 and test_b1e_001 assert the CORRECT behaviour and FAIL on the baseline.
- test_b2e_004 asserts the behaviour as it is (an exception reaches the test client) and PASSES: it proves the 500.
"""

import json

import httpx
import pytest
import redis
from django.core.cache.backends.locmem import LocMemCache
from support.fakes import FakeGateway

from onboarding.cache import SuggestionCache
from onboarding.catalogue import Catalogue
from onboarding.domain import SuggestionRequest
from onboarding.reasons import ReasonBuilder
from onboarding.router import TopicRouter
from onboarding.service import TopicSuggester
from core.proxy_probe import ForwardedHeaderProbe
from onboarding.topic_model import GatewayTopicModel

NODE = "onboarding.suggest_topics"


class Snapshots:
    def snapshot(self):
        return {"version": 1, "nodes": {NODE: {}}}


def echo_translation(messages):
    """What a model that follows the prompt does: the same number of topics back, in the same order."""
    topics = json.loads(messages[-1].content.split("(JSON data):\n", 1)[1])
    return {
        "topics": [
            {
                "title": f"[hi] {t['title_en']}",
                "title_en": t["title_en"],
                "subject": f"[hi] {t['subject']}",
                "reason": f"[hi] {t['reason']}",
            }
            for t in topics
        ]
    }


def test_b2e_001_a_wrapped_page_that_shares_topics_with_a_cached_one_cannot_be_translated():
    """B2e-001: Class 9 has 10 catalogue topics. Pages 0 and 1 are translated, so page 2 (items 8, 9, 0, 1) has two
    topics cached and two missing. The translator sends only the two missing ones, but the real reply schema
    (`TopicSuggestions.topics`, min_length=4) refuses a reply of two, so the page falls back to English."""
    cache = SuggestionCache(cache=LocMemCache("b2e-proof", {}), ttl_s=3600)
    gateway = FakeGateway().respond(NODE, echo_translation)  # validates the reply with the real schema
    suggester = TopicSuggester(
        TopicRouter(Catalogue.default()),
        ReasonBuilder(),
        GatewayTopicModel(gateway=gateway, snapshots=Snapshots()),
        cache,
    )

    def ask(page):
        return suggester.suggest(
            SuggestionRequest("school", "exam_prep", "hi", grade_or_year="Class 9", page=page)
        )

    assert [ask(0).source, ask(1).source] == ["catalogue", "catalogue"]
    page_two = ask(2)

    sent = [len(json.loads(c.messages[-1].content.split("(JSON data):\n", 1)[1])) for c in gateway.called(NODE)]
    assert sent == [4, 4, 2]  # the third call asks for two topics
    assert page_two.source == "catalogue", f"fell back to English: {page_two.source} (model calls: {sent})"
    assert page_two.topics[0].title.startswith("[hi] ")


@pytest.mark.django_db
def test_b2e_004_with_the_cache_server_down_the_onboarding_and_public_endpoints_answer_500(
    settings, signed_in_client, api_client
):
    """B2e-004: `docs/reference/onboarding.md` says a Redis outage "reads as an empty cache" and the step never fails;
    `SuggestionCache` does, but the scoped throttle runs first, in the same cache, and raises."""
    body = {"education_level": "school", "goal": "exam_prep", "grade_or_year": "9"}
    assert signed_in_client.post("/api/onboarding/topic-suggestions", body, format="json").status_code == 200

    settings.CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": "redis://127.0.0.1:1/2",  # nothing listens here
        }
    }

    with pytest.raises(redis.exceptions.ConnectionError):
        signed_in_client.post("/api/onboarding/topic-suggestions", body, format="json")
    with pytest.raises(redis.exceptions.ConnectionError):
        api_client.get("/api/public/testimonials")
    with pytest.raises(redis.exceptions.ConnectionError):
        api_client.get("/api/public/pricing")


def test_b1e_001_a_vulnerable_front_door_whose_counters_the_probe_cannot_see_still_passes():
    """B1e-001 confirmed: the site counts the address the CLIENT chose (the exact flaw the probe exists to find), but its
    throttle counters live in the site's own cache, which is not the cache `manage.py probe_forwarded_header` reads
    when it is run, as documented, from the local compose backend. The probe reports success."""
    probe_cache, site_cache = LocMemCache("probe-side", {}), LocMemCache("site-side", {})

    def vulnerable_site(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/auth/csrf":
            return httpx.Response(200, headers={"set-cookie": "csrftoken=abc; Path=/"})
        first_entry = request.headers["x-forwarded-for"].split(",")[0].strip()  # trusts the client
        site_cache.set(f"throttle_auth_{first_entry}", [1], 60)
        return httpx.Response(401, json={"detail": "Wrong email or password.", "code": "invalid_credentials"})

    client = httpx.Client(transport=httpx.MockTransport(vulnerable_site))
    report = ForwardedHeaderProbe(client, cache=probe_cache).run("https://socra.example")

    assert not report.passed, [(f.name, f.passed, f.counted) for f in report.findings]


def test_b1e_001_a_wrong_url_that_answers_404_also_passes():
    """The same false pass when nothing was counted because the request never reached the login view."""
    client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(404, text="<html>not here</html>")))

    report = ForwardedHeaderProbe(client, cache=LocMemCache("nowhere", {})).run("https://socra.example")

    assert not report.passed
