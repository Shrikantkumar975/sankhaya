from django.contrib.auth.models import User
from django.test import TestCase

from .models import Competency, UserCompetency
from .services import get_gaps, skill_table, update_scores


class ScoreTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("lena", password="x")
        self.sampling = Competency.objects.create(name="Sampling Methods", domain="STAT")
        self.sql = Competency.objects.create(name="SQL", domain="TECH")

    def test_scores_add_up_across_attempts(self):
        update_scores(self.user, [(self.sampling, True), (self.sampling, False)])
        update_scores(self.user, [(self.sampling, True), (self.sampling, True)])
        row = UserCompetency.objects.get(user=self.user, competency=self.sampling)
        self.assertEqual((row.correct, row.asked), (3, 4))
        self.assertEqual(row.score, 75.0)

    def test_gap_is_below_threshold_and_sorted_weakest_first(self):
        update_scores(self.user, [(self.sampling, True), (self.sampling, False)])   # 50%
        update_scores(self.user, [(self.sql, False), (self.sql, False)])            # 0%
        self.assertEqual([g.competency.name for g in get_gaps(self.user)], ["SQL", "Sampling Methods"])
        self.assertEqual(get_gaps(self.user, threshold=40)[0].competency.name, "SQL")
        self.assertEqual(len(get_gaps(self.user, threshold=40)), 1)

    def test_not_assessed_is_not_a_gap(self):
        table = {row["competency"].name: row for row in skill_table(self.user)}
        self.assertIsNone(table["SQL"]["score"])
        self.assertFalse(table["SQL"]["is_gap"])
        self.assertEqual(get_gaps(self.user), [])
