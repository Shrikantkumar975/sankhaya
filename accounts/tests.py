from django.contrib.auth.models import User
from django.core.management import call_command
from django.template.loader import render_to_string
from django.test import TestCase, override_settings
from django.urls import reverse


class AccountTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)

    def test_register_creates_user_profile_and_group(self):
        response = self.client.post(reverse("accounts:register"), {
            "username": "asha", "email": "asha@example.com", "role": "Learner",
            "password1": "Str0ng-pass-123", "password2": "Str0ng-pass-123",
        })
        self.assertRedirects(response, reverse("accounts:home"), fetch_redirect_response=False)
        user = User.objects.get(username="asha")
        self.assertTrue(user.groups.filter(name="Learner").exists())
        self.assertEqual(user.profile.designation, "")
        self.assertEqual(user.profile.department, "")

    def test_register_form_only_shows_account_fields(self):
        response = self.client.get(reverse("accounts:register"))
        self.assertEqual(set(response.context["form"].fields), {
            "username", "email", "role", "password1", "password2",
        })
        self.assertNotContains(response, "Posting &amp; Division")
        self.assertNotContains(response, "Department / Division")
        self.assertNotContains(response, "Designation")
        for placeholder in ("Choose a username", "name@example.com", "Create a password", "Confirm your password"):
            self.assertContains(response, f'placeholder="{placeholder}"')
        self.assertContains(response, "Select your role")

    def test_duplicate_email_is_rejected(self):
        response = self.client.post(reverse("accounts:register"), {
            "username": "other", "email": "learner1@example.com", "role": "Learner",
            "password1": "Str0ng-pass-123", "password2": "Str0ng-pass-123",
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="other").exists())

    def test_home_sends_each_role_to_its_page(self):
        self.client.login(username="learner1", password="demo12345")
        self.assertRedirects(self.client.get(reverse("accounts:home")), reverse("competencies:my_skills"))
        self.client.login(username="trainer1", password="demo12345")
        self.assertRedirects(self.client.get(reverse("accounts:home")), reverse("assessments:trainer_dashboard"))

    def test_learner_cannot_open_trainer_pages(self):
        self.client.login(username="learner1", password="demo12345")
        self.assertEqual(self.client.get(reverse("assessments:upload_material")).status_code, 403)

    def test_login_required_redirects_anonymous_users(self):
        response = self.client.get(reverse("competencies:my_skills"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response["Location"])

    def test_learner_dashboard_renders(self):
        self.client.login(username="learner1", password="demo12345")
        response = self.client.get(reverse("competencies:my_skills"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "My skills")

    def test_theme_cookie_and_unknown_theme(self):
        response = self.client.get(reverse("accounts:set_theme", args=["dark"]))
        self.assertEqual(response.cookies["theme"].value, "dark")
        self.assertEqual(self.client.get(reverse("accounts:set_theme", args=["pink"])).status_code, 404)

    def test_theme_redirect_ignores_outside_urls(self):
        response = self.client.get(reverse("accounts:set_theme", args=["dark"]) + "?next=https://evil.example/")
        self.assertEqual(response["Location"], "/")

    @override_settings(DEBUG=False, ALLOWED_HOSTS=["testserver", "localhost", "127.0.0.1"])
    def test_custom_error_pages_render_when_debug_is_false(self):
        # 404 page
        not_found = self.client.get("/no-such-page-here/")
        self.assertEqual(not_found.status_code, 404)
        self.assertContains(not_found, "Page not found", status_code=404)

        # 403 page for a learner opening a trainer-only URL
        self.client.login(username="learner1", password="demo12345")
        forbidden = self.client.get(reverse("assessments:upload_material"))
        self.assertEqual(forbidden.status_code, 403)
        self.assertContains(forbidden, "Access denied", status_code=403)

        # 500 template renders cleanly
        html_500 = render_to_string("500.html")
        self.assertIn("Something went wrong", html_500)

    def test_about_and_contact_pages_and_mail(self):
        from django.core import mail

        about_resp = self.client.get(reverse("accounts:about"))
        self.assertEqual(about_resp.status_code, 200)
        self.assertContains(about_resp, "About Sankhaya")

        contact_resp = self.client.get(reverse("accounts:contact"))
        self.assertEqual(contact_resp.status_code, 200)
        self.assertContains(contact_resp, "Contact Us")

        post_resp = self.client.post(
            reverse("accounts:contact"),
            {
                "name": "Asha Officer",
                "email": "asha@example.com",
                "subject": "Course query",
                "message": "Please add a module on PLFS sampling.",
            },
            follow=True,
        )
        self.assertEqual(post_resp.status_code, 200)
        self.assertContains(post_resp, "Your message has been sent to the administrator.")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Course query", mail.outbox[0].subject)
        self.assertIn("PLFS sampling", mail.outbox[0].body)
        self.assertEqual(mail.outbox[0].reply_to, ["asha@example.com"])
