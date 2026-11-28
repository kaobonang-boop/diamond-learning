from django.conf import settings
from django.contrib.staticfiles import finders
from django.templatetags.static import static

_HERO = "img/hero.jpg"
_SLIDES = ["img/hero.jpg", "img/hero-2.jpg", "img/hero-3.jpg", "img/hero-4.jpg", "img/hero-5.jpg"]


def site(request):
    from apps.academics.visibility import levels_for

    hero = static(_HERO) if finders.find(_HERO) else ""
    slides = [static(p) for p in _SLIDES if finders.find(p)]
    return {
        "SITE_NAME": settings.SITE_NAME,
        "HERO_IMAGE_URL": hero,
        "HERO_SLIDES": slides,
        "SUPPORT_EMAIL": settings.SUPPORT_EMAIL,
        "CURRENCY": settings.CURRENCY,
        "footer_levels": levels_for(request.user),
    }
