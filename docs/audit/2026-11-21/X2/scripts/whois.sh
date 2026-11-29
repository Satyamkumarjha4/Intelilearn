#!/bin/bash
# prints "<email> <lesson id>" of the newest x2-<tag>-* learner that has a lesson
cd "/home/satyamkumarjha/WebDev/Lesson Crafter/docs/audit/2026-11-21/X2/scripts"
./x2c.sh exec -T backend python manage.py shell -c "
from accounts.models import User
from lessons.models import Lesson
u = User.objects.filter(email__startswith='x2-$1-').order_by('-date_joined').first()
l = Lesson.objects.filter(owner=u).order_by('created_at').first()
print('WHO', u.email, l.id if l else '')
" | grep '^WHO' | cut -c5-
