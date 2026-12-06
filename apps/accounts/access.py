"""The single place that decides who may open a resource. Views must call this; never re-implement it."""
from apps.subscriptions.services import has_active_subscription


def can_access_resource(user, resource):
    """Published AND (staff OR (same level AND (active subscription OR free OR in a free topic)))."""
    if not user.is_authenticated or not user.is_active:
        return False
    if user.is_staff:
        return True
    if not resource.is_published:
        return False
    profile = getattr(user, "profile", None)
    if profile is None or profile.level_id != resource.subject.level_id:
        return False
    return resource.is_open_to_all or has_active_subscription(user)
