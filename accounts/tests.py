from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse


class AccountTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)

    def test_registration_creates_user_profile_and_role(self):
        response = self.client.post(reverse("accounts:register"), {
            "username": "asha",
            "email": "asha@example.com",
            "role": "Learner",
            "password1": "Str0ng-pass-123",
            "password2": "Str0ng-pass-123",
        })

        self.assertRedirects(response, reverse("accounts:home"), fetch_redirect_response=False)
        user = User.objects.get(username="asha")
        self.assertTrue(user.groups.filter(name="Learner").exists())
        self.assertTrue(user.profile)

    def test_learner_cannot_open_trainer_pages(self):
        self.client.login(username="learner1", password="demo12345")

        response = self.client.get(reverse("assessments:upload_material"))

        self.assertEqual(response.status_code, 403)
