"""Probe helpers for the B2d proof tests (throwaway worktree only)."""

from django.core.cache.backends.base import BaseCache
from kombu.exceptions import OperationalError


class BrokerDown:
    """MAIL_DISPATCH that behaves like Celery with the broker unreachable."""

    def __call__(self, row_id, payload):
        raise OperationalError("broker down")


class DeadCache(BaseCache):
    """A cache whose server is gone, as RedisCache is when Redis is down."""

    def __init__(self, location, params):
        super().__init__(params)

    def _boom(self, *a, **k):
        raise ConnectionError("redis down")

    add = get = set = touch = delete = get_many = has_key = incr = decr = clear = _boom
