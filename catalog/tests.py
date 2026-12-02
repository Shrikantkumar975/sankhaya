from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from competencies.models import Competency
from competencies.services import update_scores

from .models import Course
from .services import recommend


class RecommendTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("ravi", password="x")
        self.comp = Competency.objects.create(name="SQL", domain="TECH")
        self.beginner = Course.objects.create(title="SQL Basics", competency=self.comp, level=Course.Level.BEGINNER)
        self.intermediate = Course.objects.create(title="SQL Joins", competency=self.comp, level=Course.Level.INTERMEDIATE)
        self.mongo_beginner = SimpleNamespace(
            pk="mongo-beginner", competency_id=self.comp.pk, level=Course.Level.BEGINNER
        )
        self.mongo_intermediate = SimpleNamespace(
            pk="mongo-intermediate", competency_id=self.comp.pk, level=Course.Level.INTERMEDIATE
        )
        self.mongo_adapter = Mock()
        mongo_courses = [self.mongo_beginner, self.mongo_intermediate]
        self.mongo_adapter.courses_for.side_effect = lambda competency, level=None: [
            course for course in mongo_courses
            if course.competency_id == competency.pk and (level is None or course.level == level)
        ]

    def test_low_score_gets_beginner_course(self):
        update_scores(self.user, [(self.comp, False), (self.comp, False)])  # 0%
        with patch("catalog.services.get_adapter", return_value=self.mongo_adapter):
            picks = recommend(self.user)
        self.assertEqual([p["course"] for p in picks], [self.mongo_beginner])
        self.assertIn("0%", picks[0]["reason"])

    def test_medium_gap_gets_intermediate_course(self):
        update_scores(self.user, [(self.comp, True), (self.comp, False)])  # 50%
        with patch("catalog.services.get_adapter", return_value=self.mongo_adapter):
            picks = recommend(self.user)
        self.assertEqual(picks[0]["course"], self.mongo_intermediate)

    def test_no_gaps_means_no_recommendations(self):
        update_scores(self.user, [(self.comp, True)])
        with patch("catalog.services.get_adapter", return_value=self.mongo_adapter):
            self.assertEqual(recommend(self.user), [])

    def test_unconfigured_mongodb_does_not_fall_back_to_sample_courses(self):
        update_scores(self.user, [(self.comp, False), (self.comp, False)])
        with self.settings(MONGO_URI=""):
            self.assertEqual(recommend(self.user), [])

    def test_skills_dashboard_does_not_show_sample_course_fallback(self):
        update_scores(self.user, [(self.comp, False), (self.comp, False)])
        self.client.force_login(self.user)

        with self.settings(MONGO_URI=""):
            response = self.client.get(reverse("competencies:my_skills"))

        self.assertNotContains(response, self.beginner.title)
        self.assertContains(response, "No MongoDB courses match your current skill gaps yet.")

    def test_recommended_page_does_not_use_sample_courses(self):
        update_scores(self.user, [(self.comp, False), (self.comp, False)])
        self.client.force_login(self.user)

        with self.settings(MONGO_URI=""):
            response = self.client.get(reverse("catalog:recommended"))

        self.assertNotContains(response, self.beginner.title)
        self.assertContains(response, "No MongoDB courses match your current skill gaps.")


class MongoIntegrationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("mongo_user", password="x")
        self.comp = Competency.objects.create(name="Python", domain="TECH")

    def test_mongo_helpers_noop_when_uri_unset(self):
        from config.mongo import get_db, log_activity
        with self.settings(MONGO_URI=""):
            self.assertIsNone(get_db())
            self.assertIsNone(log_activity(self.user, "quiz_submitted", {"score": 5}))

    def test_mongo_course_adapter_reads_documents(self):
        from unittest.mock import MagicMock
        from catalog.adapter import MongoCourseAdapter

        fake_cursor = MagicMock()
        fake_cursor.sort.return_value = [
            {
                "_id": "507f1f77bcf86cd799439011",
                "competency_id": self.comp.pk,
                "title": "Python from MongoDB",
                "description": "Loaded via pymongo adapter",
                "level": "BEG",
                "source": "IGOT",
                "duration_hours": 4,
                "link": "https://example.org/python",
            }
        ]
        fake_collection = MagicMock()
        fake_collection.find.return_value = fake_cursor
        fake_db = {"courses": fake_collection}

        adapter = MongoCourseAdapter(fake_db)
        results = adapter.courses_for(self.comp, level="BEG")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].title, "Python from MongoDB")
        self.assertEqual(results[0].get_level_display(), "Beginner")
        self.assertEqual(results[0].get_source_display(), "iGOT Karmayogi (sample)")
