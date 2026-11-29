"""B2b audit proofs (throwaway worktree only). Each test PASSES when the defect it names is present.

- B2b-001: a plan edit after a purchase changes what a refund takes back and what the order says it gave
- B2b-001: a plan edit between checkout and payment changes what the payment grants (the price stays)
- B2b-002: three abandoned checkouts lock a learner out of buying until the provider's session ends (~a day)
- B2b-003: a refund that arrives before the payment is known is spent as `unknown_order`; the later grant stays whole
- B2b-004: erasing a learner leaves their open order open; paying it afterwards grants credits to the erased account
- B2b-007: a console give of more than the database integer holds is a 500, not a 400
"""

import uuid
from datetime import timedelta

import pytest
from django.utils import timezone

from console.audit import AuditTrail
from credits.erasure import AccountErasure
from credits.ledger import Ledger
from credits.models import Plan, PlanPeriod
from lessons.erasure import LessonErasure
from lessons.services import LessonService
from payments.errors import TooManyPending
from payments.events import OrderEvents
from payments.gateway import PaymentEvent
from payments.models import PaymentEventLog, PaymentOrder
from payments.presenters import OrderPresenter
from payments.reconcile import OrderReconciler
from quizzes.erasure import QuizErasure
from quizzes.services import QuickQuizService

pytestmark = pytest.mark.django_db


def aged(order, minutes):
    PaymentOrder.objects.filter(pk=order.pk).update(created_at=timezone.now() - timedelta(minutes=minutes))
    order.refresh_from_db()


class TestB2b001PlanEditAfterPurchase:
    def test_an_edit_up_makes_a_full_refund_record_a_phantom_shortfall(self, payments, user):
        order = payments.buy("weekly_pro", quantity=4)  # 400 credits bought: 100 now, 300 queued
        payments.send("succeeded", order)
        Plan.objects.filter(key="weekly_pro").update(credits=150)  # staff run a promotion afterwards

        [applied] = payments.send("refunded", order)  # the whole payment back

        assert Ledger().balance(user) == 0
        assert applied.shortfall == 200  # nothing was spent: 600 "owed" - 400 that existed = 200 phantom shortfall
        assert OrderPresenter.of(PaymentOrder.objects.get(pk=order.pk))["credits"] == 600  # the order now says 600

    def test_an_edit_down_lets_the_learner_keep_credits_after_a_full_refund(self, payments, user):
        order = payments.buy("weekly_pro", quantity=4)
        payments.send("succeeded", order)
        Plan.objects.filter(key="weekly_pro").update(credits=50)

        [applied] = payments.send("refunded", order)

        order.refresh_from_db()
        assert order.refunded_paise == order.amount_paise and applied.outcome == "applied"
        statuses = list(PlanPeriod.objects.filter(user=user).order_by("position").values_list("status", flat=True))
        assert statuses == ["active", "queued", "ended", "ended"]  # only 200 "owed": two weeks survive the refund
        assert Ledger().balance(user) == 100  # still spendable after every paisa came back
        later = Ledger(clock=_Clock(timezone.now() + timedelta(days=7, minutes=1)))
        later.activate_periods(user)
        assert later.balance(user) == 100  # week 2 starts and grants another 100: 200 credits kept in all

    def test_an_edit_between_checkout_and_payment_changes_the_grant_not_the_price(self, payments, user):
        order = payments.buy("weekly_pro", quantity=2)  # priced 2 x 14,700 paise for 2 x 100 credits
        assert order.amount_paise == 29400
        Plan.objects.filter(key="weekly_pro").update(credits=50)

        payments.send("succeeded", order)  # the learner pays the price they were shown

        assert list(PlanPeriod.objects.filter(user=user).values_list("credits", flat=True)) == [50, 50]
        assert Ledger().balance(user) == 50  # paid for 200, granted 100


class _Clock:
    def __init__(self, at):
        self.at = at

    def now(self):
        return self.at


class TestB2b002AbandonedCheckouts:
    def test_three_abandoned_checkouts_lock_buying_while_the_provider_still_says_pending(self, payments, user):
        orders = [payments.buy() for _ in range(3)]  # three times to the provider's page and back without paying
        for order in orders:
            aged(order, 6 * 60)  # six hours later
        OrderReconciler().run()  # the sweep asks: the provider says the sessions are still open

        assert all(PaymentOrder.objects.get(pk=o.pk).status == "pending" for o in orders)
        with pytest.raises(TooManyPending):
            payments.buy()


class TestB2b003RefundBeforeThePaymentIsKnown:
    def test_the_refund_is_consumed_and_the_later_grant_is_never_taken_back(self, payments, user):
        order = payments.buy("one_time", credits=100)  # the success webhook is lost
        refund = PaymentEvent(
            event_id="refund:re_1", kind=PaymentEvent.REFUNDED, provider_ref="", amount_paise=order.amount_paise,
            currency="INR", occurred_at=timezone.now(), payment_ref="pay_status",
        )  # fmt: skip
        assert OrderEvents().apply("scripted", refund).outcome == "unknown_order"

        payments.says_paid(order)  # the sweep then hears the payment went through (payment_ref "pay_status")
        aged(order, 16)
        OrderReconciler().run()
        again = OrderEvents().apply("scripted", refund)  # the provider retries the refund event

        order.refresh_from_db()
        assert order.status == "fulfilled" and order.refunded_paise == 0
        assert again.outcome == "duplicate"
        assert Ledger().balance(user) == 100  # the money went back, the credits stayed
        assert PaymentEventLog.objects.get(event_id="refund:re_1").outcome == "unknown_order"


class TestB2b004ErasureLeavesOpenOrders:
    def test_an_order_paid_after_erasure_grants_credits_to_the_erased_account(self, payments, user, settings):
        staff = type(user).objects.create_user("staff@example.com", password="x-Long-pass-123", is_staff=True)
        order = payments.buy("one_time", credits=100)
        AccountErasure(
            lessons=LessonService(erasure=LessonErasure(_NoThreads())),
            quizzes=QuickQuizService(erasure=QuizErasure(_NoThreads())),
            trail=AuditTrail(staff),
        ).erase(user)
        order.refresh_from_db()
        assert order.status == "pending"  # still open after the erasure

        payments.send("succeeded", order)

        user.refresh_from_db()
        assert user.deleted_at is not None and Ledger().balance(user) == 100


class _NoThreads:
    def delete(self, thread_ids):
        return 0


def test_b2b_007_a_huge_console_give_is_a_database_error(user):
    from django.db import DataError

    staff = type(user).objects.create_user("root2@example.com", password="x-Long-pass-123", is_staff=True)
    from console.services.wallets import WalletPanel

    with pytest.raises(DataError):
        WalletPanel(AuditTrail(staff)).adjust(user.pk, 3_000_000_000, "typo", uuid.uuid4())
