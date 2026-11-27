from .models import StudentActivity


def record(user, action, resource=None):
    if user.is_authenticated and getattr(user, "is_student", False):
        StudentActivity.objects.create(user=user, action=action, resource=resource)
