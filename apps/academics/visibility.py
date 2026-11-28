from .models import ExamLevel


def levels_for(user):
    """Active levels this visitor should see.

    A signed-in student sees only their own level; visitors and staff without a student
    profile see them all. This only shapes what pages list: access to resources is
    enforced separately on the server.
    """
    levels = ExamLevel.objects.filter(is_active=True)
    profile = getattr(user, "profile", None) if getattr(user, "is_authenticated", False) else None
    if profile is not None:
        return levels.filter(pk=profile.level_id)
    return levels
