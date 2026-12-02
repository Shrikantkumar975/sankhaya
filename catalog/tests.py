from unittest.mock import Mock, patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from competencies.models import Competency
from competencies.services import update_scores

from .adapter import MongoCourseAdapter
from .models import Course
from .services import recommend


class CourseRecommendationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("ravi", password="x")
        self.competency = Competency.objects.create(name="SQL", domain="TECH")
        self.sample_course = Course.objects.create(
            title="SQL sample course",
            competency=self.competency,
            level=Course.Level.BEGINNER,
        )

    def test_low_score_recommends_a_mongodb_course(self):
        update_scores(self.user, [(self.competency, False), (self.competency, False)])
        mongo_document = {
            "_id": "mongo-course-1",
            "competency_id": self.competency.pk,
            "title": "MongoDB SQL for beginners",
            "description": "A course loaded from MongoDB",
            "level": "BEG",
            "source": "IGOT",
            "duration_hours": 4,
            "link": "https://example.org/sql",
        }
        cursor = Mock()
        cursor.sort.return_value = [mongo_document]
        collection = Mock()
        collection.find.return_value = cursor
        adapter = MongoCourseAdapter({"courses": collection})

        with patch("catalog.services.get_adapter", return_value=adapter):
            picks = recommend(self.user)

        self.assertEqual(len(picks), 1)
        self.assertEqual(picks[0]["course"].title, "MongoDB SQL for beginners")
        self.assertIn("0%", picks[0]["reason"])
        self.assertNotEqual(picks[0]["course"].title, self.sample_course.title)

    def test_recommendation_pages_do_not_fall_back_to_sample_courses(self):
        update_scores(self.user, [(self.competency, False), (self.competency, False)])
        self.client.force_login(self.user)

        with self.settings(MONGO_URI=""):
            self.assertEqual(recommend(self.user), [])
            skills_page = self.client.get(reverse("competencies:my_skills"))
            recommendations_page = self.client.get(reverse("catalog:recommended"))

        self.assertNotContains(skills_page, self.sample_course.title)
        self.assertNotContains(recommendations_page, self.sample_course.title)
