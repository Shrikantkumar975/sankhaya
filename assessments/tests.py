import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from competencies.models import UserCompetency

from .llm import analyze_attempt_topics, generate_questions
from .models import Attempt, AttemptAnswer, Material, Question


@patch.dict("os.environ", {"GEMINI_API_KEY": ""})
class QuizFlowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)
        cls.material = Material.objects.get(title__startswith="Introduction to Sampling")

    def setUp(self):
        self.client.login(username="learner1", password="demo12345")

    def _answers(self):
        return {f"q_{question.pk}": question.correct for question in self.material.approved_questions()}

    @patch("assessments.views.log_activity")
    def test_correct_quiz_updates_attempt_and_competency_score(self, mock_log_activity):
        response = self.client.post(
            reverse("assessments:take_quiz", args=[self.material.pk]),
            self._answers(),
        )

        attempt = Attempt.objects.get()
        self.assertRedirects(response, reverse("assessments:quiz_result", args=[attempt.pk]))
        self.assertEqual((attempt.score, attempt.total), (5, 5))
        sampling = UserCompetency.objects.get(
            user__username="learner1",
            competency__name="Sampling Methods",
        )
        self.assertEqual((sampling.correct, sampling.asked), (3, 3))

    @patch("assessments.views.log_activity")
    def test_learner_cannot_view_another_users_result(self, mock_log_activity):
        self.client.post(
            reverse("assessments:take_quiz", args=[self.material.pk]),
            self._answers(),
        )
        attempt = Attempt.objects.get()
        other_user = User.objects.create_user("intruder", password="pw12345678")
        self.client.force_login(other_user)

        response = self.client.get(reverse("assessments:quiz_result", args=[attempt.pk]))

        self.assertEqual(response.status_code, 404)


class TrainerWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)
        cls.material = Material.objects.get(title__startswith="Introduction to Sampling")

    def setUp(self):
        self.client.login(username="trainer1", password="demo12345")
        self.competency = self.material.competency

    @patch("assessments.views.save_material_extraction")
    @patch("assessments.views.log_activity")
    def test_material_upload_and_owner_only_delete_cascade(
        self,
        mock_log_activity,
        mock_save_material_extraction,
    ):
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            upload = SimpleUploadedFile(
                "notes.txt",
                b"A sample is part of the population.",
            )
            response = self.client.post(
                reverse("assessments:upload_material"),
                {
                    "title": "Notes",
                    "competency": self.competency.pk,
                    "file": upload,
                },
            )
            material = Material.objects.get(title="Notes")
            self.assertRedirects(response, reverse("assessments:material_detail", args=[material.pk]))
            self.assertIn("A sample is part", material.text)

            question = Question.objects.create(
                material=material,
                competency=self.competency,
                text="What is a sample?",
                option_a="Part of a population",
                option_b="The whole population",
                option_c="A chart",
                option_d="A database",
                correct="A",
                explanation="A sample is a subset of a population.",
            )
            attempt = Attempt.objects.create(
                user=User.objects.get(username="learner1"),
                material=material,
                score=0,
                total=1,
            )

            other_trainer = User.objects.create_user("trainer2", password="pw12345678")
            other_trainer.groups.add(Group.objects.get(name="Trainer"))
            self.client.force_login(other_trainer)
            denied = self.client.post(reverse("assessments:delete_material", args=[material.pk]))
            self.assertEqual(denied.status_code, 404)
            self.assertTrue(Material.objects.filter(pk=material.pk).exists())

            self.client.login(username="trainer1", password="demo12345")
            file_path = Path(media_root) / material.file.name
            self.assertTrue(file_path.exists())
            with self.captureOnCommitCallbacks(execute=True) as callbacks:
                deleted = self.client.post(reverse("assessments:delete_material", args=[material.pk]))

            self.assertRedirects(deleted, reverse("assessments:trainer_home"))
            self.assertEqual(len(callbacks), 1)
            self.assertFalse(file_path.exists())
            self.assertFalse(Material.objects.filter(pk=material.pk).exists())
            self.assertFalse(Question.objects.filter(pk=question.pk).exists())
            self.assertFalse(Attempt.objects.filter(pk=attempt.pk).exists())

    @patch("assessments.views.log_activity")
    def test_trainer_can_edit_and_approve_questions(self, mock_log_activity):
        question = self.material.questions.first()
        response = self.client.post(
            reverse("assessments:edit_question", args=[self.material.pk, question.pk]),
            {
                "text": "Updated question?",
                "option_a": question.option_a,
                "option_b": question.option_b,
                "option_c": question.option_c,
                "option_d": question.option_d,
                "correct": question.correct,
                "explanation": question.explanation,
                "difficulty": question.difficulty,
                "status": question.status,
            },
        )
        self.assertRedirects(response, reverse("assessments:material_detail", args=[self.material.pk]))
        question.refresh_from_db()
        self.assertEqual(question.text, "Updated question?")

        draft = Question.objects.create(
            material=self.material,
            competency=self.competency,
            text="Draft question?",
            option_a="A",
            option_b="B",
            option_c="C",
            option_d="D",
            correct="A",
            explanation="Explanation.",
            status=Question.Status.DRAFT,
        )
        self.client.post(reverse("assessments:approve_all", args=[self.material.pk]))
        draft.refresh_from_db()
        self.assertEqual(draft.status, Question.Status.APPROVED)

    def test_gemini_generation_saves_valid_drafts_and_skips_duplicates(self):
        existing_text = self.material.questions.first().text
        response = MagicMock()
        response.text = json.dumps([
            {
                "question": existing_text,
                "option_a": "A", "option_b": "B", "option_c": "C", "option_d": "D",
                "correct": "A", "explanation": "Duplicate.", "difficulty": "easy",
            },
            {
                "question": "New generated question?",
                "option_a": "A", "option_b": "B", "option_c": "C", "option_d": "D",
                "correct": "B", "explanation": "B is correct.", "difficulty": "easy",
            },
        ])
        fake_genai = MagicMock()
        fake_genai.GenerativeModel.return_value.generate_content.return_value = response

        with patch.dict("os.environ", {"GEMINI_API_KEY": "fake-key"}):
            with patch.dict(sys.modules, {"google.generativeai": fake_genai}):
                saved = generate_questions(self.material, count=5)

        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0].text, "New generated question?")
        self.assertEqual(saved[0].status, Question.Status.DRAFT)

    def test_result_topics_use_gemini_or_deterministic_fallback(self):
        learner = User.objects.get(username="learner1")
        question = self.material.approved_questions().first()
        attempt = Attempt.objects.create(user=learner, material=self.material, score=0, total=1)
        answer = AttemptAnswer.objects.create(
            attempt=attempt,
            question=question,
            selected="D",
            is_correct=False,
        )

        with patch.dict("os.environ", {"GEMINI_API_KEY": ""}):
            fallback_topics, fallback_source = analyze_attempt_topics(attempt, [answer])
        self.assertEqual(fallback_source, "fallback")
        self.assertTrue(fallback_topics[0]["needs_practice"])

        response = MagicMock()
        response.text = json.dumps([{"topic": "Sampling Basics", "correct": 0, "total": 1}])
        fake_genai = MagicMock()
        fake_genai.GenerativeModel.return_value.generate_content.return_value = response
        with patch.dict("os.environ", {"GEMINI_API_KEY": "fake-key"}):
            with patch.dict(sys.modules, {"google.generativeai": fake_genai}):
                ai_topics, ai_source = analyze_attempt_topics(attempt, [answer])

        self.assertEqual(ai_source, "ai")
        self.assertEqual(ai_topics[0]["topic"], "Sampling Basics")
