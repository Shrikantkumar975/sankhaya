from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from competencies.models import UserCompetency

from .models import Attempt, Material, Question
from .services import extract_text


@patch.dict("os.environ", {"GEMINI_API_KEY": ""})
class QuizFlowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)
        cls.material = Material.objects.get(title__startswith="Introduction to Sampling")

    def setUp(self):
        self.client.login(username="learner1", password="demo12345")

    def _answers(self, wrong_for=()):
        data = {}
        for q in self.material.approved_questions():
            data[f"q_{q.pk}"] = "D" if q.pk in wrong_for and q.correct != "D" else q.correct
        return data

    def test_all_correct_scores_full_marks_and_updates_competencies(self):
        response = self.client.post(reverse("assessments:take_quiz", args=[self.material.pk]), self._answers())
        attempt = Attempt.objects.get()
        self.assertRedirects(response, reverse("assessments:quiz_result", args=[attempt.pk]))
        self.assertEqual((attempt.score, attempt.total), (5, 5))
        self.assertEqual(self.client.session["last_attempt_id"], attempt.pk)
        sampling = UserCompetency.objects.get(competency__name="Sampling Methods")
        self.assertEqual((sampling.correct, sampling.asked), (3, 3))

    @patch.dict("os.environ", {"GEMINI_API_KEY": ""})
    def test_wrong_answers_create_a_gap_and_result_page_loads(self):
        ids = list(self.material.approved_questions().values_list("pk", flat=True))
        self.client.post(reverse("assessments:take_quiz", args=[self.material.pk]), self._answers(wrong_for=ids))
        attempt = Attempt.objects.get()
        self.assertLess(attempt.score, 5)
        self.assertEqual(self.client.get(reverse("assessments:quiz_result", args=[attempt.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("competencies:my_skills")).status_code, 200)
        self.assertEqual(self.client.get(reverse("catalog:recommended")).status_code, 200)

    def test_submitting_nothing_saves_no_attempt(self):
        self.client.post(reverse("assessments:take_quiz", args=[self.material.pk]), {})
        self.assertEqual(Attempt.objects.count(), 0)

    def test_users_cannot_open_other_peoples_results(self):
        self.client.post(reverse("assessments:take_quiz", args=[self.material.pk]), self._answers())
        attempt = Attempt.objects.get()
        User.objects.create_user("intruder", password="pw12345678")
        self.client.login(username="intruder", password="pw12345678")
        self.assertEqual(self.client.get(reverse("assessments:quiz_result", args=[attempt.pk])).status_code, 404)

    def test_other_pages_render(self):
        self.assertEqual(self.client.get(reverse("assessments:quiz_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("assessments:take_quiz", args=[self.material.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("catalog:course_list") + "?level=BEG").status_code, 200)


class UploadTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)

    def setUp(self):
        self.client.login(username="trainer1", password="demo12345")
        from competencies.models import Competency
        self.comp = Competency.objects.get(name="Sampling Methods")

    def test_text_file_upload_creates_material(self):
        upload = SimpleUploadedFile("notes.txt", b"A sample is a part of the population.\n\n\n\nIt is studied.")
        response = self.client.post(reverse("assessments:upload_material"),
                                    {"title": "Notes", "competency": self.comp.pk, "file": upload})
        material = Material.objects.get(title="Notes")
        self.assertRedirects(response, reverse("assessments:material_detail", args=[material.pk]))
        self.assertIn("A sample is a part", material.text)
        self.assertEqual(self.client.get(reverse("assessments:material_detail", args=[material.pk])).status_code, 200)

    def test_wrong_file_type_is_rejected(self):
        upload = SimpleUploadedFile("notes.docx", b"binary")
        response = self.client.post(reverse("assessments:upload_material"),
                                    {"title": "Bad", "competency": self.comp.pk, "file": upload})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Material.objects.filter(title="Bad").exists())

    def test_empty_submission_is_rejected(self):
        response = self.client.post(reverse("assessments:upload_material"), {"title": "Empty", "competency": self.comp.pk})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Material.objects.filter(title="Empty").exists())

    def test_extract_text_rejects_unreadable_pdf(self):
        with self.assertRaises(ValueError):
            extract_text(SimpleUploadedFile("broken.pdf", b"not a real pdf"))


# ── Phase 2: LLM tests (mocked) ──────────────────────────────────────────────

from unittest.mock import MagicMock, patch  # noqa: E402

from .llm import _chunk_text, _item_is_valid, _parse_and_validate  # noqa: E402


class LLMUnitTests(TestCase):
    """Tests for llm.py helpers — no network calls, no API key required."""

    def test_chunk_text_splits_long_text(self):
        # Build a long text with paragraph breaks so the splitter can act on them.
        para = "word " * 100  # 500 chars per paragraph
        text = "\n".join([para] * 12)  # 12 paragraphs ≈ 6000 chars
        chunks = _chunk_text(text, size=500)
        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            self.assertLessEqual(len(chunk), 600)  # small tolerance

    def test_chunk_text_hard_splits_no_newline_text(self):
        # A single very long paragraph with no newlines must still be split.
        text = "x" * 5000
        chunks = _chunk_text(text, size=500)
        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            self.assertLessEqual(len(chunk), 500)

    def test_chunk_text_returns_one_chunk_for_short_text(self):
        chunks = _chunk_text("Short text.", size=500)
        self.assertEqual(len(chunks), 1)

    def test_chunk_text_handles_empty_string(self):
        self.assertEqual(_chunk_text("", size=500), [])

    def test_item_is_valid_accepts_good_item(self):
        item = {
            "question": "What is Django?", "option_a": "A framework", "option_b": "A snake",
            "option_c": "A database", "option_d": "A language", "correct": "A",
            "explanation": "Django is a web framework.", "difficulty": "easy",
        }
        self.assertTrue(_item_is_valid(item))

    def test_item_is_valid_normalises_correct_to_uppercase(self):
        item = {
            "question": "Q?", "option_a": "A", "option_b": "B",
            "option_c": "C", "option_d": "D", "correct": "b",
            "explanation": "Because B.", "difficulty": "medium",
        }
        self.assertTrue(_item_is_valid(item))
        self.assertEqual(item["correct"], "B")

    def test_item_is_valid_rejects_wrong_correct_letter(self):
        item = {
            "question": "Q?", "option_a": "A", "option_b": "B",
            "option_c": "C", "option_d": "D", "correct": "E",
            "explanation": "Explanation.",
        }
        self.assertFalse(_item_is_valid(item))

    def test_item_is_valid_rejects_missing_explanation(self):
        item = {
            "question": "Q?", "option_a": "A", "option_b": "B",
            "option_c": "C", "option_d": "D", "correct": "A",
            "explanation": "",
        }
        self.assertFalse(_item_is_valid(item))

    def test_parse_strips_markdown_fences(self):
        raw = '```json\n[{"question":"Q?","option_a":"A","option_b":"B","option_c":"C","option_d":"D","correct":"A","explanation":"Exp."}]\n```'
        result = _parse_and_validate(raw)
        self.assertEqual(len(result), 1)

    def test_parse_returns_empty_on_invalid_json(self):
        self.assertEqual(_parse_and_validate("not json at all"), [])

    def test_parse_wraps_single_object_in_list(self):
        raw = '{"question":"Q?","option_a":"A","option_b":"B","option_c":"C","option_d":"D","correct":"C","explanation":"Exp."}'
        result = _parse_and_validate(raw)
        self.assertEqual(len(result), 1)


class GenerateQuestionsIntegrationTests(TestCase):
    """Tests for generate_questions() with the Gemini model fully mocked."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)
        cls.material = Material.objects.get(title__startswith="Introduction to Sampling")

    def setUp(self):
        self.client.login(username="trainer1", password="demo12345")

    def _mock_response(self, questions):
        """Return a MagicMock that looks like a Gemini GenerateContentResponse."""
        mock = MagicMock()
        mock.text = __import__("json").dumps(questions)
        return mock

    def _good_question(self, suffix="1"):
        return {
            "question": f"Test question {suffix}?",
            "option_a": "Alpha", "option_b": "Beta",
            "option_c": "Gamma", "option_d": "Delta",
            "correct": "A", "explanation": "Alpha is correct.",
            "difficulty": "easy",
        }

    @patch.dict("os.environ", {"GEMINI_API_KEY": "fake-key"})
    @patch("assessments.views.generate_questions")   # patch where it is *used*, not where defined
    def test_generate_view_shows_success_message(self, mock_gen):
        mock_gen.return_value = [MagicMock()]   # pretend 1 question was saved
        url = reverse("assessments:generate", args=[self.material.pk])
        response = self.client.post(url, follow=True)
        self.assertEqual(response.status_code, 200)
        mock_gen.assert_called_once_with(self.material)

    @patch.dict("os.environ", {"GEMINI_API_KEY": "fake-key"})
    @patch("assessments.views.generate_questions")   # patch where it is *used*
    def test_generate_view_shows_error_on_runtime_error(self, mock_gen):
        mock_gen.side_effect = RuntimeError("Gemini API error: quota exceeded")
        url = reverse("assessments:generate", args=[self.material.pk])
        response = self.client.post(url, follow=True)
        self.assertContains(response, "Gemini API error")

    def test_edit_question_get_renders_form(self):
        question = self.material.questions.first()
        url = reverse("assessments:edit_question", args=[self.material.pk, question.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, question.text)

    def test_edit_question_post_updates_text(self):
        question = self.material.questions.first()
        url = reverse("assessments:edit_question", args=[self.material.pk, question.pk])
        data = {
            "text": "Updated question text?",
            "option_a": question.option_a, "option_b": question.option_b,
            "option_c": question.option_c, "option_d": question.option_d,
            "correct": question.correct, "explanation": question.explanation,
            "difficulty": question.difficulty, "status": question.status,
        }
        response = self.client.post(url, data)
        self.assertRedirects(response, reverse("assessments:material_detail", args=[self.material.pk]))
        question.refresh_from_db()
        self.assertEqual(question.text, "Updated question text?")

    def test_delete_question_removes_it(self):
        question = self.material.questions.first()
        count_before = self.material.questions.count()
        url = reverse("assessments:delete_question", args=[self.material.pk, question.pk])
        response = self.client.post(url)
        self.assertRedirects(response, reverse("assessments:material_detail", args=[self.material.pk]))
        self.assertEqual(self.material.questions.count(), count_before - 1)

    def test_trainer_can_delete_material_and_related_quiz_data(self):
        question = self.material.questions.first()
        Attempt.objects.create(user=User.objects.get(username="trainer1"),
                               material=self.material, score=1, total=1)
        url = reverse("assessments:delete_material", args=[self.material.pk])

        response = self.client.post(url)

        self.assertRedirects(response, reverse("assessments:trainer_home"))
        self.assertFalse(Material.objects.filter(pk=self.material.pk).exists())
        self.assertFalse(Question.objects.filter(pk=question.pk).exists())
        self.assertFalse(Attempt.objects.filter(material_id=self.material.pk).exists())

    def test_trainer_home_shows_material_delete_action(self):
        response = self.client.get(reverse("assessments:trainer_home"))

        self.assertContains(response, "Delete Introduction to Sampling")
        self.assertContains(response, reverse("assessments:delete_material", args=[self.material.pk]))

    def test_material_delete_requires_post(self):
        url = reverse("assessments:delete_material", args=[self.material.pk])

        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertTrue(Material.objects.filter(pk=self.material.pk).exists())

    def test_trainer_cannot_delete_another_trainers_material(self):
        from django.contrib.auth.models import Group
        other = User.objects.create_user("trainer2", password="pw12345678")
        other.groups.add(Group.objects.get(name="Trainer"))
        self.client.login(username="trainer2", password="pw12345678")
        url = reverse("assessments:delete_material", args=[self.material.pk])

        response = self.client.post(url)

        self.assertEqual(response.status_code, 404)
        self.assertTrue(Material.objects.filter(pk=self.material.pk).exists())

    def test_learner_cannot_edit_questions(self):
        self.client.login(username="learner1", password="demo12345")
        question = self.material.questions.first()
        url = reverse("assessments:edit_question", args=[self.material.pk, question.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 403)

    def test_learner_cannot_delete_questions(self):
        self.client.login(username="learner1", password="demo12345")
        question = self.material.questions.first()
        url = reverse("assessments:delete_question", args=[self.material.pk, question.pk])
        response = self.client.post(url)
        self.assertEqual(response.status_code, 403)

    def test_trainer_cannot_access_other_trainers_material(self):
        from django.contrib.auth.models import Group
        other = User.objects.create_user("trainer2", password="pw12345678")
        other.groups.add(Group.objects.get(name="Trainer"))
        self.client.login(username="trainer2", password="pw12345678")
        self.assertEqual(self.client.get(reverse("assessments:material_detail", args=[self.material.pk])).status_code, 404)

    def test_approve_all_marks_drafts_as_approved(self):
        draft = Question.objects.create(
            material=self.material, competency=self.material.competency,
            text="Draft question?", option_a="A", option_b="B", option_c="C", option_d="D",
            correct="A", explanation="Exp.", status=Question.Status.DRAFT,
        )
        response = self.client.post(reverse("assessments:approve_all", args=[self.material.pk]))
        self.assertRedirects(response, reverse("assessments:material_detail", args=[self.material.pk]))
        draft.refresh_from_db()
        self.assertEqual(draft.status, Question.Status.APPROVED)

    @patch.dict("os.environ", {"GEMINI_API_KEY": ""})
    def test_generate_questions_raises_without_api_key(self):
        from .llm import generate_questions
        with self.assertRaisesMessage(RuntimeError, "GEMINI_API_KEY is not set"):
            generate_questions(self.material)

    @patch.dict("os.environ", {"GEMINI_API_KEY": "fake-key"})
    def test_generate_questions_saves_drafts_and_skips_duplicates(self):
        import sys
        from .llm import generate_questions

        existing_text = self.material.questions.first().text
        fake_genai = MagicMock()
        fake_model = fake_genai.GenerativeModel.return_value
        fake_model.generate_content.return_value = self._mock_response([
            {
                "question": existing_text,  # duplicate — should be skipped
                "option_a": "A", "option_b": "B", "option_c": "C", "option_d": "D",
                "correct": "A", "explanation": "Dup.", "difficulty": "easy",
            },
            self._good_question("unique"),
        ])

        count_before = self.material.questions.count()
        with patch.dict(sys.modules, {"google.generativeai": fake_genai}):
            saved = generate_questions(self.material, count=5)

        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0].status, Question.Status.DRAFT)
        self.assertEqual(saved[0].text, "Test question unique?")
        self.assertEqual(self.material.questions.count(), count_before + 1)

    def test_analyze_attempt_topics_with_gemini_and_fallback(self):
        import sys
        from .models import Attempt, AttemptAnswer
        from .llm import analyze_attempt_topics

        learner = User.objects.get(username="learner1")
        q = self.material.approved_questions().first()
        attempt = Attempt.objects.create(user=learner, material=self.material, score=0, total=1)
        AttemptAnswer.objects.create(attempt=attempt, question=q, selected="D", is_correct=False)
        answers = list(attempt.answers.select_related("question", "question__competency"))

        # Fallback when GEMINI_API_KEY is empty
        with patch.dict("os.environ", {"GEMINI_API_KEY": ""}):
            topics, source = analyze_attempt_topics(attempt, answers)
        self.assertEqual(source, "fallback")
        self.assertEqual(len(topics), 1)
        self.assertTrue(topics[0]["needs_practice"])

        # Gemini AI response when GEMINI_API_KEY is set
        fake_genai = MagicMock()
        fake_genai.GenerativeModel.return_value.generate_content.return_value = self._mock_response([
            {"topic": "Sampling Basics", "correct": 0, "total": 1}
        ])
        with patch.dict("os.environ", {"GEMINI_API_KEY": "fake-key"}), patch.dict(sys.modules, {"google.generativeai": fake_genai}):
            topics, source = analyze_attempt_topics(attempt, answers)
        self.assertEqual(source, "ai")
        self.assertEqual(topics[0]["topic"], "Sampling Basics")
        self.assertTrue(topics[0]["needs_practice"])
