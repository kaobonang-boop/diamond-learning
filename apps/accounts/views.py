from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import PasswordChangeView, PasswordResetConfirmView, PasswordResetView
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django_ratelimit.decorators import ratelimit

from apps.academics.models import ExamLevel
from apps.dashboard.activity import record
from apps.dashboard.models import StudentActivity

from .forms import LoginForm, ProfileForm, RegistrationForm, StyledPasswordChangeForm, StyledSetPasswordForm


def _safe_next(request):
    target = request.POST.get("next") or request.GET.get("next") or ""
    ok = url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure())
    return target if ok else ""


@ratelimit(key="ip", rate="10/h", method="POST", block=True)
def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard:home")
    initial = {}
    code = request.GET.get("level", "").upper()
    if code:
        level = ExamLevel.objects.filter(code=code, is_active=True).first()
        if level:
            initial["level"] = level.pk
    form = RegistrationForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        record(user, StudentActivity.Action.LOGIN)
        messages.success(request, f"Welcome to Diamond Learning, {user.get_short_name()}.")
        return redirect(_safe_next(request) or "dashboard:home")
    return render(request, "accounts/register.html", {"form": form, "next": _safe_next(request)})


@ratelimit(key="ip", rate="20/15m", method="POST", block=True)
def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard:home")
    form = LoginForm(request, request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.user)
        record(form.user, StudentActivity.Action.LOGIN)
        nxt = _safe_next(request)
        if nxt:
            return redirect(nxt)
        return redirect("manage:home" if form.user.is_staff and not form.user.is_student else "dashboard:home")
    return render(request, "accounts/login.html", {"form": form, "next": request.GET.get("next", "")})


@require_POST
def logout_view(request):
    logout(request)
    messages.success(request, "You have been signed out.")
    return redirect("core:home")


@login_required
def profile(request):
    form = ProfileForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Your details have been updated.")
        return redirect("accounts:profile")
    return render(request, "accounts/profile.html", {"form": form})


class PasswordChange(PasswordChangeView):
    form_class = StyledPasswordChangeForm
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("accounts:profile")

    def form_valid(self, form):
        messages.success(self.request, "Your password has been changed.")
        return super().form_valid(form)


class PasswordReset(PasswordResetView):
    template_name = "accounts/password_reset.html"
    email_template_name = "accounts/email/password_reset.txt"
    subject_template_name = "accounts/email/password_reset_subject.txt"
    success_url = reverse_lazy("accounts:password_reset_done")

    @classmethod
    def as_view(cls, **kw):
        return ratelimit(key="ip", rate="5/h", method="POST", block=True)(super().as_view(**kw))


class PasswordResetConfirm(PasswordResetConfirmView):
    template_name = "accounts/password_reset_confirm.html"
    form_class = StyledSetPasswordForm
    success_url = reverse_lazy("accounts:password_reset_complete")
