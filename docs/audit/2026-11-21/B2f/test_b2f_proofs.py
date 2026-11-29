"""B2f proofs (throwaway; lives only in the audit worktree). Every test asserts the CURRENT (baseline) behaviour, so a
green run means the suspected defect is real. No network, no real provider: a fake chat factory only."""

from datetime import timedelta

import pytest
from rest_framework.test import APIClient

from accounts.models import PendingSignup, User
from console.models import AuditEntry
from lessons.models import FlowSettings, GraphRun
from lessons.stages import Stage
from llm_registry.models import ModelCall
from llm_registry.resolver import RegistryResolver

pytestmark = pytest.mark.django_db


@pytest.fixture
def make_run(lesson):
    def _make(lesson_=None, **fields):
        defaults = dict(graph=GraphRun.Graph.FLOW, trigger=GraphRun.Trigger.START, status=GraphRun.Status.SUCCEEDED)
        return GraphRun.objects.create(lesson=lesson_ or lesson, **{**defaults, **fields})

    return _make


# P1 -------------------------------------------------------------------------------------------------------------
def test_p1_retry_audit_before_holds_the_stage_after_the_retry(staff_client, make_run, make_lesson, queue):
    lesson = make_lesson(stage=Stage.FAILED, error="boom")
    failed = make_run(lesson, status="failed")
    assert staff_client.post(f"/api/console/runs/{failed.id}/retry").status_code == 202
    entry = AuditEntry.objects.get(action="run.retry")
    print("P1 before=", entry.before)
    assert entry.before["lesson_stage"] != Stage.FAILED  # the lesson WAS failed before the retry


# P2 -------------------------------------------------------------------------------------------------------------
def test_p2_staff_retry_holds_the_learners_credits(staff_client, make_run, make_lesson, queue, credits_on, user):
    credits_on.fund(user, 100)
    lesson = make_lesson(stage=Stage.FAILED, error="boom")
    failed = make_run(lesson, status="failed")
    before = credits_on.reserved(user)
    response = staff_client.post(f"/api/console/runs/{failed.id}/retry")
    print("P2 status", response.status_code, "reserved before/after", before, credits_on.reserved(user))
    assert response.status_code == 202 and credits_on.reserved(user) > before


def test_p2b_staff_retry_of_a_broke_learner_is_a_402_on_a_console_route(
    staff_client, make_run, make_lesson, queue, credits_on, user
):
    lesson = make_lesson(stage=Stage.FAILED, error="boom")
    failed = make_run(lesson, status="failed")
    detail = staff_client.get(f"/api/console/runs/{failed.id}").json()
    response = staff_client.post(f"/api/console/runs/{failed.id}/retry")
    print("P2b can_retry=", detail["can_retry"], "retry status", response.status_code, response.json())
    assert detail["can_retry"] is True and response.status_code != 202


# P3 -------------------------------------------------------------------------------------------------------------
def test_p3_the_reason_typed_for_an_approval_survives_the_approved_learners_erasure(
    staff_client, signup, mailbox, django_capture_on_commit_callbacks
):
    from credits.erasure import AccountErasure

    assert signup.register(email="w@example.com", name="Wanda Waiting").status_code == 202
    pending = PendingSignup.objects.get(email="w@example.com")
    reason = "Phoned her mother, Mrs Waiting, on 98765 43210"
    with django_capture_on_commit_callbacks(execute=True):
        r = staff_client.post(f"/api/console/signups/{pending.pk}/approve", {"reason": reason}, format="json")
    assert r.status_code == 200
    learner = User.objects.get(email="w@example.com")
    AccountErasure().erase(learner)
    entry = AuditEntry.objects.get(action="signup.approved")
    print("P3 after erasure:", entry.after)
    assert entry.after["reason"] == reason and entry.after["learner_id"] == str(learner.pk)


# P4 -------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "body",
    [
        {"media_sources": 5},
        {"media_sources": "wikimedia"},
        {"media_sources": ["bogus"]},
        {"allowed_media_licenses": []},
        {"alignment_max_rounds": 32767},
        {"prereq_trigger_max_correct": 32767},
    ],
)
def test_p4_flow_settings_accept_values_the_graph_cannot_use(staff_client, body):
    r = staff_client.patch("/api/console/flow-settings", body, format="json")
    print("P4", body, r.status_code)
    assert r.status_code == 200
    assert {k: FlowSettings.load().snapshot()[k] for k in body} == body


def test_p4b_an_empty_flow_settings_change_writes_a_change_log_entry(staff_client):
    assert staff_client.patch("/api/console/flow-settings", {}, format="json").status_code == 200
    e = AuditEntry.objects.get()
    print("P4b", e.before == e.after)
    assert e.before == e.after


def test_p4c_the_bd01_boundaries(staff_client):
    ok = staff_client.patch("/api/console/flow-settings", {"band_fail_below": 89, "band_excellent_above": 90}, format="json")
    eq = staff_client.patch("/api/console/flow-settings", {"band_fail_below": 90, "band_excellent_above": 90}, format="json")
    hi = staff_client.patch("/api/console/flow-settings", {"band_excellent_above": 101}, format="json")
    zero = staff_client.patch("/api/console/flow-settings", {"band_fail_below": 0, "band_excellent_above": 1}, format="json")
    print("P4c", ok.status_code, eq.status_code, hi.status_code, zero.status_code)
    assert (ok.status_code, eq.status_code, hi.status_code, zero.status_code) == (200, 400, 400, 200)


# P5 -------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("path,method", [
    ("/api/console/flow-settings", "patch"), ("/api/console/providers/gemini", "patch"),
    ("/api/console/models/{m}", "patch"), ("/api/console/nodes/lesson.plan", "put"),
    ("/api/console/models", "post"),
])
@pytest.mark.parametrize("body", [[{}], [[1]], None])
def test_p5_a_list_or_null_body_is_a_server_error(staff_client, registry, path, method, body):
    url = path.format(m=registry.models["flash"].id)
    r = getattr(staff_client, method)(url, body, format="json")
    print("P5", method, url, body, r.status_code)
    assert r.status_code in (400, 500)


# P6 -------------------------------------------------------------------------------------------------------------
def test_p6_junk_token_oracle(staff_client, learner_client, db):
    anon = APIClient()
    junk = APIClient()
    junk.credentials(HTTP_AUTHORIZATION="Bearer not.a.token")
    codes = {
        "anon console": anon.get("/api/console/overview").status_code,
        "junk console": junk.get("/api/console/overview").status_code,
        "junk bogus path": junk.get("/api/consolex/overview").status_code,
        "junk lessons": junk.get("/api/lessons").status_code,
        "anon lessons": anon.get("/api/lessons").status_code,
        "learner console": learner_client.get("/api/console/overview").status_code,
    }
    print("P6", codes)
    assert codes["anon console"] == 404


def test_p6b_a_deactivated_staff_member_with_a_live_token(staff_client, staff_user):
    User.objects.filter(pk=staff_user.pk).update(is_active=False)
    r = staff_client.get("/api/console/overview")
    print("P6b deactivated staff ->", r.status_code)
    assert r.status_code in (401, 404)


def test_p6c_a_demoted_staff_member_with_a_live_token(staff_client, staff_user):
    User.objects.filter(pk=staff_user.pk).update(is_staff=False)
    r = staff_client.get("/api/console/overview")
    print("P6c demoted staff ->", r.status_code)
    assert r.status_code == 404


# P7 (fakes only) ----------------------------------------------------------------------------------------------------
class FakeChat:
    calls = 0

    def invoke(self, messages):
        FakeChat.calls += 1
        from langchain_core.messages import AIMessage

        return AIMessage(content="pong")

    def with_structured_output(self, schema, method=None, include_raw=False):
        class R:
            def invoke(self, m):
                FakeChat.calls += 1
                from langchain_core.messages import AIMessage

                return {"raw": AIMessage(content=""), "parsed": schema(ok=True, word="pong"), "parsing_error": None}

        return R()

    def bind_tools(self, tools):
        class R:
            def invoke(self, m):
                FakeChat.calls += 1
                from langchain_core.messages import AIMessage

                return AIMessage(content="", tool_calls=[{"name": "get_server_time", "args": {}, "id": "1"}])

        return R()


def test_p7_a_probe_is_not_metered_not_rate_limited_and_runs_on_a_disabled_model(staff_client, registry, monkeypatch):
    from llm_registry.models import LLMModel, Provider

    FakeChat.calls = 0
    monkeypatch.setattr("llm_registry.providers.CHAT_MODEL_FACTORY", lambda m, t: FakeChat())
    Provider.objects.filter(key="gemini").update(is_enabled=False, rpm_limit=1)
    LLMModel.objects.filter(pk=registry.models["flash"].pk).update(is_enabled=False)
    for _ in range(3):
        r = staff_client.post(f"/api/console/models/{registry.models['flash'].id}/probe")
        assert r.status_code == 200
    print("P7 fake calls", FakeChat.calls, "ModelCall rows", ModelCall.objects.count())
    assert FakeChat.calls >= 12 and ModelCall.objects.count() == 0


# P8 -------------------------------------------------------------------------------------------------------------
def test_p8_cancelling_a_quiz_run_from_the_console(staff_client, quiz):
    run = GraphRun.objects.create(
        quick_quiz=quiz, graph=GraphRun.Graph.QUICK_QUIZ, trigger=GraphRun.Trigger.START, status="running"
    )
    r = staff_client.post(f"/api/console/runs/{run.id}/cancel")
    print("P8 status", r.status_code, r.json() if r.status_code < 500 else "")
    assert r.status_code in (202, 409, 500)


def test_p8b_cancelling_a_grading_run_of_a_ready_lesson(staff_client, make_lesson, make_run):
    lesson = make_lesson(stage=Stage.READY)
    run = make_run(lesson, graph="grade_test", trigger="grade", status="running")
    r = staff_client.post(f"/api/console/runs/{run.id}/cancel")
    lesson.refresh_from_db()
    print("P8b", r.status_code, lesson.stage)
    assert r.status_code == 202


# P9 -------------------------------------------------------------------------------------------------------------
def test_p9_disabling_the_only_model_of_a_required_step_is_accepted_and_unflagged(staff_client, registry):
    registry.bind("lesson.plan", "flash")
    r = staff_client.patch(f"/api/console/models/{registry.models['flash'].id}", {"enabled": False}, format="json")
    p = staff_client.patch("/api/console/providers/gemini", {"enabled": False}, format="json")
    RegistryResolver().invalidate()
    node = RegistryResolver().snapshot().to_json()["nodes"]["lesson.plan"]
    attention = staff_client.get("/api/console/overview").json()["attention"]
    print("P9", r.status_code, p.status_code, "chain", node["chain"], "attention kinds", [a["kind"] for a in attention])
    assert r.status_code == 200 and p.status_code == 200 and node["chain"] == []


# P10 -----------------------------------------------------------------------------------------------------------
def test_p10_reads_of_learner_data_are_not_logged(staff_client, make_run, lesson):
    run = make_run()
    staff_client.get("/api/console/runs?q=ada@example.com")
    staff_client.get(f"/api/console/runs/{run.id}")
    staff_client.get("/api/console/learners")
    staff_client.get(f"/api/console/learners/{lesson.owner_id}/verification")
    print("P10 audit rows after 4 reads of learner data:", AuditEntry.objects.count())
    assert AuditEntry.objects.count() == 0


# P11 ------------------------------------------------------------------------------------------------------------
def test_p11_what_the_console_says_about_media_values(staff_client):
    for body in ({"media_sources": "wikimedia"}, {"allowed_media_licenses": []}, {"media_sources": 5},
                 {"media_sources": {"a": 1}}, {"media_sources": ["bogus"]}, {"allowed_media_licenses": [7]}):
        r = staff_client.patch("/api/console/flow-settings", body, format="json")
        print("P11", body, r.status_code, r.json() if r.status_code == 400 else "")


def test_p11b_a_non_list_media_source_value_crashes_the_media_agent_tool_builder():
    from graph.media.library import MediaLibrary

    FlowSettings.load()
    FlowSettings.objects.filter(pk=1).update(media_sources=5)
    stored = FlowSettings.load().media_sources
    from graph.nodes.media_agent import sources_of

    with pytest.raises(TypeError):
        MediaLibrary.default().tools(object(), sources_of({"settings": {"media_sources": stored}}))


# P1b ------------------------------------------------------------------------------------------------------------
def test_p1b_retry_after_a_stop_records_the_resumed_stage_as_before(staff_client, make_run, make_lesson, queue):
    lesson = make_lesson(stage=Stage.GENERATING if hasattr(Stage, "GENERATING") else Stage.PREPARING_DIAGNOSTIC)
    stopped_in = lesson.stage
    run = make_run(lesson, status="running")
    assert staff_client.post(f"/api/console/runs/{run.id}/cancel").status_code == 202
    lesson.refresh_from_db()
    assert lesson.stage == Stage.FAILED
    r = staff_client.post(f"/api/console/runs/{run.id}/retry")
    entry = AuditEntry.objects.get(action="run.retry")
    print("P1b stopped_in", stopped_in, "retry", r.status_code, "audit before", entry.before)
    assert r.status_code == 202


# P6d ------------------------------------------------------------------------------------------------------------
def test_p6d_a_signed_in_learner_without_the_csrf_header_sees_a_403_on_console_only(user):
    client = APIClient(enforce_csrf_checks=True)
    client.get("/api/auth/csrf")
    token = client.cookies["csrftoken"].value
    r = client.post("/api/auth/login", {"email": user.email, "password": "correct-horse-battery-staple"}, format="json",
                    HTTP_X_CSRFTOKEN=token)
    assert r.status_code == 200
    codes = {
        "console cancel, no csrf": client.post("/api/console/runs/00000000-0000-0000-0000-000000000000/cancel").status_code,
        "console cancel, csrf": client.post("/api/console/runs/00000000-0000-0000-0000-000000000000/cancel", HTTP_X_CSRFTOKEN=token).status_code,
        "bogus path, no csrf": client.post("/api/nothing/here").status_code,
    }
    print("P6d", codes)
    assert codes["console cancel, csrf"] == 404


def test_p12_no_op_edits_write_entries_on_registry_routes(staff_client, registry):
    staff_client.patch("/api/console/providers/gemini", {}, format="json")
    staff_client.patch(f"/api/console/models/{registry.models['flash'].id}", {}, format="json")
    print("P12 entries", list(AuditEntry.objects.values_list("action", flat=True)))
    assert AuditEntry.objects.count() == 2


# P13 ------------------------------------------------------------------------------------------------------------
def test_p13_erased_accounts_stay_in_the_learner_list_and_the_totals(staff_client, user, other_user):
    from credits.erasure import AccountErasure

    AccountErasure().erase(other_user)
    body = staff_client.get("/api/console/learners").json()
    rows = [(r["name"], r["email"], r["is_staff"]) for r in body["results"]]
    print("P13 rows", rows, "summary", body["summary"])
    assert body["summary"]["total"] == 3  # staff + ada + the erased one
