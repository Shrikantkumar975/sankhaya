from competencies.services import get_gaps

from .adapter import get_adapter
from .models import Course


def recommend(user, limit=5):
    """Courses for the learner's skill gaps, weakest competency first.

    Score below 40% -> prefer Beginner courses, otherwise Intermediate.
    """
    adapter = get_adapter()
    if adapter is None:
        return []

    picks, seen = [], set()
    for gap in get_gaps(user):
        level = Course.Level.BEGINNER if gap.score < 40 else Course.Level.INTERMEDIATE
        courses = adapter.courses_for(gap.competency, level) or adapter.courses_for(gap.competency)
        for course in courses:
            if course.pk in seen:
                continue
            seen.add(course.pk)
            picks.append({"course": course, "reason": f"Your {gap.competency.name} score is {gap.score:g}%"})
            if len(picks) == limit:
                return picks
    return picks
