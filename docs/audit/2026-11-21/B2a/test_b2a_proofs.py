"""Audit B2a proof tests (throwaway worktree, never merged).

Use cases:
- a recurring plan edited to 0 credits makes every later movement of a buyer's wallet fail (B2a-001)
- a recurring plan edited to 0 days makes fulfilment of a paid purchase fail (B2a-001)
- an erased account with a queued plan period is granted that period's credits after the forfeit (B2a-002)
- editing the `streak.repair` price changes nothing a learner pays (B2a-003)
- `repair_window_hours` changes nothing (B2a-004)
"""

from datetime import timedelta

import pytest
from django.db import IntegrityError, transaction

from credits.erasure import AccountErasure
from credits.earning.repair import StreakRepairService
from credits.models import CreditSettings, Plan, PlanPeriod
from credits.plans.activator import PeriodActivator
from credits.plans.desk import PurchaseDesk
from credits.plans.fulfilment import PlanFulfilment
from credits.plans.seed import PlanSeed
from credits.pricing.book import PriceCatalog
from credits.pricing.seed import PriceSeed

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def seeded(db):
    PlanSeed().apply()
    PriceSeed().apply()


def buy(ledger, user, plan, **kw):
    return PlanFulfilment(ledger=ledger).fulfil(PurchaseDesk(ledger=ledger).open(user, plan, **kw))


def test_zero_credit_plan_bricks_the_wallet_once_its_period_starts(user, ledger, clock, give):
    give(user, 5, source="signup")
    buy(ledger, user, "monthly_pro")  # runs now
    Plan.objects.filter(key="weekly_pro").update(credits=0)  # what the console's plan PATCH allows
    buy(ledger, user, "weekly_pro")  # queued behind the month: fulfilment succeeds
    assert PlanPeriod.objects.filter(user=user, credits=0).count() == 1
    clock.advance(days=29)
    with pytest.raises(IntegrityError), transaction.atomic():
        ledger.grant(user, "daily", 1, "proof-grant-1")
    with pytest.raises(IntegrityError), transaction.atomic():
        ledger.place_hold(user, 1, "lesson.create", "proof-hold-1")


def test_zero_day_plan_cannot_be_fulfilled_after_payment(user, ledger):
    Plan.objects.filter(key="weekly_pro").update(period_days=0)
    purchase = PurchaseDesk(ledger=ledger).open(user, "weekly_pro")  # the order is opened and could be paid
    with pytest.raises(ValueError):
        PlanFulfilment(ledger=ledger).fulfil(purchase)


def test_erased_account_is_granted_a_queued_period_after_its_forfeit(user, ledger, clock):
    buy(ledger, user, "monthly_pro")
    buy(ledger, user, "pro_plus")  # queued: starts in 28 days
    report = AccountErasure(ledger=ledger).erase(user)
    assert report.forfeited == 500
    assert ledger.balance(user) == 0
    clock.advance(days=28, minutes=1)
    swept = PeriodActivator().sweep(ledger)
    assert swept.started == 1
    assert ledger.balance(user) == 750  # an anonymised, inactive account now holds 750 credits


def test_editing_the_streak_repair_price_changes_nothing(user, ledger, clock):
    PriceCatalog().revise("streak.repair", 5, by="staff@example.com", now=clock.now())
    outlook = StreakRepairService(ledger=ledger).outlook(user)
    assert outlook.cost == 1  # read from CreditSettings.repair_cost, not the live price


def test_repair_window_hours_changes_nothing(user, ledger, clock):
    from credits.models import StreakDay

    service = StreakRepairService(ledger=ledger)
    today = service.today(user)
    StreakDay.objects.create(user=user, local_date=today - timedelta(days=3), created_at=clock.now())
    settings = CreditSettings.load()
    for hours in (24, 48, 96, 1000):
        settings.repair_window_hours = hours
        settings.save()
        assert service.outlook(user, today).reason == "nothing_to_repair"
