from django import template
from django.templatetags.static import static

from apps.academics.subject_art import photo_for

register = template.Library()


@register.filter
def subject_photo(subject):
    """Static URL of a subject's photo, or an empty string when it has none."""
    key = photo_for(subject.name, subject.level.code)
    return static(f"img/subjects/{key}.jpg") if key else ""
