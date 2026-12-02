"""Scoring logic lives here (not in views) so it is easy to test."""
from collections import OrderedDict

from django.conf import settings
from django.db import transaction
from django.db.models import F

from .models import Competency, UserCompetency


def update_scores(user, results):
    """Add one quiz attempt to the learner's totals.

    `results` is an iterable of (competency, is_correct) pairs, one per question.
    All rows are updated in one transaction, so scores are never half-updated.
    """
    totals = OrderedDict()
    for competency, is_correct in results:
        entry = totals.setdefault(competency.pk, [competency, 0, 0])
        entry[1] += 1 if is_correct else 0
        entry[2] += 1

    with transaction.atomic():
        for competency, correct, asked in totals.values():
            row, _ = UserCompetency.objects.get_or_create(user=user, competency=competency)
            UserCompetency.objects.filter(pk=row.pk).update(
                correct=F("correct") + correct, asked=F("asked") + asked
            )


def get_gaps(user, threshold=None):
    """Assessed competencies below the threshold, weakest first."""
    threshold = settings.GAP_THRESHOLD if threshold is None else threshold
    rows = UserCompetency.objects.filter(user=user, asked__gt=0).select_related("competency")
    return sorted((r for r in rows if r.score < threshold), key=lambda r: r.score)


def skill_table(user, threshold=None):
    """One row per competency (assessed or not) for the My Skills page."""
    threshold = settings.GAP_THRESHOLD if threshold is None else threshold
    scores = {r.competency_id: r for r in UserCompetency.objects.filter(user=user)}
    table = []
    for comp in Competency.objects.all():
        row = scores.get(comp.pk)
        score = row.score if row else None
        table.append(
            {
                "competency": comp,
                "score": score,
                "asked": row.asked if row else 0,
                "is_gap": score is not None and score < threshold,
            }
        )
    return table
