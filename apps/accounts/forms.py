from django import forms
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.forms import PasswordChangeForm, SetPasswordForm
from django.contrib.auth.password_validation import validate_password
from django.db import transaction

from apps.academics.models import ExamLevel

from .models import StudentProfile

User = get_user_model()


class RegistrationForm(forms.Form):
    full_name = forms.CharField(max_length=150, label="Full name")
    email = forms.EmailField(label="Email address")
    level = forms.ModelChoiceField(queryset=ExamLevel.objects.none(), empty_label="Choose your level", label="Examination level")
    school_name = forms.CharField(max_length=150, required=False, label="School (optional)")
    password1 = forms.CharField(widget=forms.PasswordInput, label="Password", strip=False)
    password2 = forms.CharField(widget=forms.PasswordInput, label="Confirm password", strip=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["level"].queryset = ExamLevel.objects.filter(is_active=True)
        self.fields["level"].label_from_instance = lambda o: f"{o.code}: {o.name}"

    def clean_full_name(self):
        return " ".join(self.cleaned_data["full_name"].split())

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists. Try signing in.")
        return email

    def clean(self):
        data = super().clean()
        p1, p2 = data.get("password1"), data.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "The two passwords do not match.")
        elif p1:
            probe = User(email=data.get("email", ""), full_name=data.get("full_name", ""))
            try:
                validate_password(p1, probe)
            except forms.ValidationError as exc:
                self.add_error("password1", exc)
        return data

    @transaction.atomic
    def save(self):
        d = self.cleaned_data
        user = User.objects.create_user(email=d["email"], password=d["password1"], full_name=d["full_name"])
        StudentProfile.objects.create(user=user, level=d["level"], school_name=d.get("school_name", ""))
        return user


class LoginForm(forms.Form):
    email = forms.EmailField(label="Email address")
    password = forms.CharField(widget=forms.PasswordInput, strip=False)

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user = None
        super().__init__(*args, **kwargs)

    def clean(self):
        data = super().clean()
        email, password = data.get("email"), data.get("password")
        if email and password:
            self.user = authenticate(self.request, username=email, password=password)
            if self.user is None:
                raise forms.ValidationError("That email and password do not match an active account.")
        return data


class ProfileForm(forms.Form):
    """Students may edit their name and school. Level is deliberately absent."""

    full_name = forms.CharField(max_length=150, label="Full name")
    school_name = forms.CharField(max_length=150, required=False, label="School")

    def __init__(self, *args, user, **kwargs):
        self.user = user
        initial = {"full_name": user.full_name, "school_name": getattr(getattr(user, "profile", None), "school_name", "")}
        super().__init__(*args, initial=initial, **kwargs)

    def save(self):
        self.user.full_name = " ".join(self.cleaned_data["full_name"].split())
        self.user.save(update_fields=["full_name"])
        if hasattr(self.user, "profile"):
            self.user.profile.school_name = self.cleaned_data["school_name"]
            self.user.profile.save(update_fields=["school_name", "updated_at"])


class StyledPasswordChangeForm(PasswordChangeForm):
    pass


class StyledSetPasswordForm(SetPasswordForm):
    pass
