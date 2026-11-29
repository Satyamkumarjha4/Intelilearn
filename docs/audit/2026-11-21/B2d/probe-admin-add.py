import pytest
pytestmark = pytest.mark.django_db
PW = "correct-horse-battery-staple"


def test_admin_add_user_by_post(admin_client):
    from django.urls import reverse
    from accounts.models import User
    r = admin_client.post(reverse("admin:accounts_user_add"), {"email": "Added@Example.com", "name": "Added",
                          "password1": PW, "password2": PW, "usable_password": "true",
                          "profile-TOTAL_FORMS": "1", "profile-INITIAL_FORMS": "0", "profile-MIN_NUM_FORMS": "0",
                          "profile-MAX_NUM_FORMS": "1", "profile-0-preferred_language": "en"})
    made = User.objects.filter(email="Added@Example.com").first()
    print("ADMIN add", r.status_code, made and (made.email_canonical, made.is_email_verified, made.has_usable_password(), hasattr(made, "profile")))
    assert made is not None
