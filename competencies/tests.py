from django.contrib.auth.models import User
from django.test import TestCase

from .models import Competency, UserCompetency
from .services import get_gaps, update_scores


class ScoreTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("lena", password="x")
        self.sampling = Competency.objects.create(name="Sampling Methods", domain="STAT")
        self.sql = Competency.objects.create(name="SQL", domain="TECH")
        self.unassessed = Competency.objects.create(name="Python", domain="TECH")

    def test_scores_add_up_across_attempts(self):
        update_scores(self.user, [(self.sampling, True), (self.sampling, False)])
        update_scores(self.user, [(self.sampling, True), (self.sampling, True)])

        row = UserCompetency.objects.get(user=self.user, competency=self.sampling)
        self.assertEqual((row.correct, row.asked, row.score), (3, 4, 75.0))

    def test_gaps_only_include_assessed_scores_below_threshold_in_order(self):
        update_scores(self.user, [(self.sampling, True), (self.sampling, False)])
        update_scores(self.user, [(self.sql, False), (self.sql, False)])

        gaps = get_gaps(self.user)

        self.assertEqual([gap.competency for gap in gaps], [self.sql, self.sampling])
        self.assertEqual([gap.competency for gap in get_gaps(self.user, threshold=40)], [self.sql])
        self.assertNotIn(self.unassessed, [gap.competency for gap in gaps])
