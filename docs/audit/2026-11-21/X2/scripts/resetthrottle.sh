#!/bin/bash
# Clears DRF throttle counters in the X2 stack's own Redis (a test-harness step on the X2 stack only).
cd "/home/satyamkumarjha/WebDev/Lesson Crafter/docs/audit/2026-11-21/X2/scripts"
./x2c.sh exec -T backend python manage.py shell -c "
import os, redis
from django.conf import settings
loc = settings.CACHES['default']['LOCATION']
loc = loc[0] if isinstance(loc, (list, tuple)) else loc
r = redis.Redis.from_url(loc)
n = 0
for k in r.scan_iter('*'):
    r.delete(k); n += 1
print('THROTTLE-KEYS-CLEARED', n)
"
