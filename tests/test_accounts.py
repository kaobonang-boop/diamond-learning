from django.urls import reverse

from apps.accounts.models import User

from .base import PW, DiamondTestCase


class RegistrationTests(DiamondTestCase):
    def data(self, **kw):
        d = {"full_name": "Neo  Kgosi", "email": "Neo@Example.com", "level": self.jce.pk, "school_name": "", "password1": PW, "password2": PW}
        d.update(kw)
        return d

    def test_registers_student_with_level_and_logs_in(self):
        r = self.client.post(reverse("accounts:register"), self.data())
        self.assertRedirects(r, reverse("dashboard:home"))
        u = User.objects.get(email="neo@example.com")
        self.assertEqual(u.full_name, "Neo Kgosi")
        self.assertEqual(u.profile.level, self.jce)
        self.assertEqual(int(self.client.session["_auth_user_id"]), u.pk)

    def test_duplicate_email_case_insensitive(self):
        r = self.client.post(reverse("accounts:register"), self.data(email="JCE@example.com"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "already exists")

    def test_password_mismatch_and_weak(self):
        self.assertContains(self.client.post(reverse("accounts:register"), self.data(password2="nope")), "do not match")
        self.assertContains(self.client.post(reverse("accounts:register"), self.data(password1="12345", password2="12345")), "too short")
        self.assertFalse(User.objects.filter(email="neo@example.com").exists())

    def test_level_required(self):
        r = self.client.post(reverse("accounts:register"), self.data(level=""))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(User.objects.filter(email="neo@example.com").exists())

    def test_level_prefill_from_query(self):
        r = self.client.get(reverse("accounts:register") + "?level=BGCSE")
        self.assertContains(r, f'value="{self.bgcse.pk}" selected')


class AuthTests(DiamondTestCase):
    def test_login_logout(self):
        r = self.client.post(reverse("accounts:login"), {"email": "JCE@example.com", "password": PW})
        self.assertRedirects(r, reverse("dashboard:home"))
        self.assertEqual(self.client.post(reverse("accounts:logout")).status_code, 302)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_requires_post(self):
        self.login(self.student)
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)

    def test_wrong_password_and_suspended(self):
        self.assertContains(self.client.post(reverse("accounts:login"), {"email": "jce@example.com", "password": "bad"}), "do not match")
        self.student.is_active = False
        self.student.save()
        self.assertContains(self.client.post(reverse("accounts:login"), {"email": "jce@example.com", "password": PW}), "do not match")

    def test_next_redirect_only_internal(self):
        r = self.client.post(reverse("accounts:login"), {"email": "jce@example.com", "password": PW, "next": "https://evil.example/"})
        self.assertRedirects(r, reverse("dashboard:home"))

    def test_dashboard_requires_login(self):
        r = self.client.get(reverse("dashboard:home"))
        self.assertEqual(r.status_code, 302)
        self.assertIn("/accounts/login/", r["Location"])

    def test_staff_without_profile_goes_to_manage(self):
        r = self.client.post(reverse("accounts:login"), {"email": "staff@example.com", "password": PW})
        self.assertRedirects(r, reverse("manage:home"), fetch_redirect_response=False)

    def test_password_reset_sends_email_and_does_not_reveal_accounts(self):
        from django.core import mail
        self.client.post(reverse("accounts:password_reset"), {"email": "jce@example.com"})
        self.client.post(reverse("accounts:password_reset"), {"email": "nobody@example.com"})
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/accounts/password/reset/", mail.outbox[0].body)

    def test_profile_cannot_change_level(self):
        self.login(self.student)
        self.client.post(reverse("accounts:profile"), {"full_name": "New Name", "school_name": "X", "level": self.bgcse.pk})
        self.student.refresh_from_db()
        self.student.profile.refresh_from_db()
        self.assertEqual(self.student.full_name, "New Name")
        self.assertEqual(self.student.profile.level, self.jce)

    def test_password_change(self):
        self.login(self.student)
        r = self.client.post(reverse("accounts:password_change"), {"old_password": PW, "new_password1": "another-long-pass-2", "new_password2": "another-long-pass-2"})
        self.assertEqual(r.status_code, 302)
        self.student.refresh_from_db()
        self.assertTrue(self.student.check_password("another-long-pass-2"))
