from .models import AuditLog


def log(request, action, target=None, **detail):
    ip = (request.META.get("REMOTE_ADDR") or None)
    AuditLog.objects.create(
        actor=request.user if request.user.is_authenticated else None,
        actor_email=getattr(request.user, "email", ""),
        action=action,
        target_type=type(target).__name__ if target is not None else "",
        target_id=str(getattr(target, "pk", "")) if target is not None else "",
        detail={k: str(v) for k, v in detail.items()},
        ip_address=ip,
    )
