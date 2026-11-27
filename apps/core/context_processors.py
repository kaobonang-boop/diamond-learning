from django.conf import settings
from django.contrib.staticfiles import finders
from django.templatetags.static import static

_HERO = "img/hero.jpg"


def site(request):
    from apps.academics.models import ExamLevel

    hero = static(_HERO) if finders.find(_HERO) else ""
    return {
        "SITE_NAME": settings.SITE_NAME,
        "HERO_IMAGE_URL": hero,
        "SUPPORT_EMAIL": settings.SUPPORT_EMAIL,
        "CURRENCY": settings.CURRENCY,
        "footer_levels": ExamLevel.objects.filter(is_active=True),
    }
