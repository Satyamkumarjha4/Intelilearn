"""B3b-002 candidate proof (standalone file; NOT RUN YET, B3b was code-reading only).

Run in a throwaway worktree, against the docker test Postgres only:

    git worktree add ../socra-proof-B3b audit-baseline-2026-11-21
    cp docs/audit/2026-11-21/B3b/test_b3b_expiry_proof.py ../socra-proof-B3b/tests/credits/
    cd ../socra-proof-B3b && PYTEST_WORKERS=4 make test-for FILE=tests/credits/test_b3b_expiry_proof.py
    cd - && git worktree remove ../socra-proof-B3b

It PASSES when the defect is present: credits that a plan period gave, which should lapse at the end of the period,
are still spendable 60+ days later after two "park a reserve across the expiry, then let it go" cycles. The ledger
audit still balances, so nothing would notice.
"""

from datetime import timedelta

import pytest
from support.clock import FakeClock

from credits.audit import LedgerAudit
from credits.ledger import Ledger
from credits.models import CreditBucket

pytestmark = pytest.mark.django_db


def test_B3B_PROOF_002_plan_credits_outlive_their_period_by_parking_them_in_a_reserve(user):
    clock = FakeClock()
    ledger = Ledger(clock=clock)
    started = clock.now()
    period_end = started + timedelta(days=7)  # a Weekly Pro period: 100 credits until the period ends
    ledger.grant(user, "subscription", 100, "proof-period", expires_at=period_end)

    for cycle in (1, 2, 3):
        # Just before the credits lapse, park them all in reserves (a paused quick quiz's calibration walk, a queued
        # build, ...): here directly, as the gate does.
        clock.set(period_end - timedelta(minutes=5))
        held = ledger.place_hold(user, ledger.balance(user), "quiz.create", f"proof-hold-{cycle}")
        # After the instant they lapse, let the reserve go (Delete the quiz, Stop the build): full release.
        clock.set(period_end + timedelta(minutes=5))
        ledger.release(held.hold.pk)
        refund = CreditBucket.objects.filter(user=user, source="refund").order_by("-created_at").first()
        print(f"B3B 002 cycle {cycle}: balance {ledger.balance(user)}, now lapsing {refund.expires_at:%Y-%m-%d}")
        period_end = refund.expires_at  # the refund bucket lasts refund_valid_days (30) from the release

    assert ledger.balance(user) == 100  # still all there, 7 + 3 x 30 days after the plan's period ended
    assert clock.now() - started > timedelta(days=60)
    assert LedgerAudit().check(user).ok  # the books balance: nothing flags it
