"""B2c audit proofs, second batch (written by the resumed B2c run; throwaway worktree only, never merged). As in the
first batch, each test PASSES on the baseline, and its passing is the defect.

- B2c-009: a registry row saved inside a transaction (the console's ProviderService/ModelService, the Django admin,
  `seed_registry`) clears the resolver cache before the commit; a resolve by another worker in that gap caches the
  old registry with no expiry, so a provider switched off stays routed until the next registry save
- B2c-010: the default seed gives two Groq layers an output cap below their node's minimum output, and the registry
  accepts and routes them (`diagnostic.generate` 4,500 < 8,192 and `lesson.plan` 5,000 < 8,192)
- B2c-011: the fake-LLM refusals (llm_registry.E001/E002) run under `manage.py check` (including `--deploy`), but
  `bootstrap`'s `call_command("migrate")` skips checks and uvicorn runs none, so nothing on the documented start path
  refuses (design.md 4.27 says "refuses to start"). The first draft of this proof wrongly claimed `check --deploy`
  skips them; the resumed run corrected it.
"""

import threading

import pytest
from django.core.checks import run_checks
from django.core.management import call_command
from django.core.management.base import SystemCheckError
from django.db import connection, transaction

from llm_registry.models import NodeModelBinding, Provider
from llm_registry.node_specs import NODE_SPECS
from llm_registry.resolver import RegistryResolver
from llm_registry.seed import DefaultRegistry
from llm_registry.serialization import RegistrySerializer


def chain(key="learner.assess"):
    return [m.provider_key for m in RegistryResolver().resolve()[key].chain]


@pytest.mark.django_db(transaction=True)
def test_b2c_009_a_provider_switched_off_in_a_transaction_stays_routed(bind, flash, llama):
    bind("learner.assess", llama, priority=0)
    bind("learner.assess", flash, priority=1)
    assert chain() == ["groq", "gemini"]

    def another_worker_resolves():
        try:
            RegistryResolver().resolve()  # a lesson created on another worker, between the clear and the commit
        finally:
            connection.close()

    with transaction.atomic():  # what ProviderService.update, the admin's change form and seed_registry do
        groq = Provider.objects.get(key="groq")
        groq.is_enabled = False
        groq.save()  # post_save clears the cache now, while the change is still uncommitted
        worker = threading.Thread(target=another_worker_resolves)
        worker.start()
        worker.join()

    assert Provider.objects.get(key="groq").is_enabled is False  # committed: staff switched Groq off
    assert chain() == ["groq", "gemini"]  # but every new lesson is still routed to it (cache timeout=None)


def test_b2c_010_the_default_seed_caps_two_groq_layers_below_their_spec_minimum(db):
    data = DefaultRegistry().build()
    below = sorted(
        (node["node_key"], b["model"], b["max_output_tokens"], NODE_SPECS[node["node_key"]].min_output_tokens)
        for node in data["nodes"]
        for b in node["bindings"]
        if b.get("max_output_tokens") and b["max_output_tokens"] < NODE_SPECS[node["node_key"]].min_output_tokens
    )
    assert below == [
        ("diagnostic.generate", "openai/gpt-oss-120b", 4500, 8192),
        ("lesson.plan", "openai/gpt-oss-120b", 5000, 8192),
    ]

    RegistrySerializer().load(data)  # every binding passes full_clean (problems() reads the model's 65,536)
    capped = NodeModelBinding.objects.get(node__node_key="diagnostic.generate", priority=0)
    assert capped.problems() == []
    first = RegistryResolver().resolve()["diagnostic.generate"].chain[0]
    assert (first.provider_key, first.params["max_tokens"]) == ("groq", 4500)  # the Quick check's first layer


@pytest.mark.django_db
def test_b2c_011_the_fake_llm_refusal_is_not_on_the_start_path(settings, monkeypatch):
    settings.DEBUG = False
    monkeypatch.setenv("FAKE_LLM_API_KEY", "set-on-purpose")

    assert "llm_registry.E002" in {m.id for m in run_checks(include_deployment_checks=True)}  # `check --deploy` does
    call_command("migrate", interactive=False, verbosity=0)  # what bootstrap calls: checks skipped, no refusal
    with pytest.raises(SystemCheckError, match="llm_registry.E002"):
        call_command("migrate", interactive=False, verbosity=0, skip_checks=False)
