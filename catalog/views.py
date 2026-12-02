from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.shortcuts import render

from competencies.models import Competency

from .adapter import CourseCatalogUnavailable
from .models import Course
from .services import recommend


@login_required
def course_list(request):
    """Browse the sample catalogue. Filters come from the query string (GET, Unit IV)."""
    from django.db.models import Count

    all_courses = Course.objects.select_related("competency")
    courses = all_courses
    competency_id = request.GET.get("competency", "")
    level = request.GET.get("level", "")
    source = request.GET.get("source", "")
    if competency_id.isdigit():
        courses = courses.filter(competency_id=int(competency_id))
    if level in Course.Level.values:
        courses = courses.filter(level=level)
    if source in Course.Source.values:
        courses = courses.filter(source=source)

    competency_facets = (
        Competency.objects.annotate(course_count=Count("courses"))
        .filter(course_count__gt=0)
        .order_by("name")
    )
    level_counts = dict(all_courses.values_list("level").annotate(c=Count("id")))
    level_facets = [
        {"value": val, "label": label, "count": level_counts.get(val, 0)}
        for val, label in Course.Level.choices
        if level_counts.get(val, 0) > 0
    ]
    source_counts = dict(all_courses.values_list("source").annotate(c=Count("id")))
    source_facets = [
        {"value": val, "label": label, "count": source_counts.get(val, 0)}
        for val, label in Course.Source.choices
        if source_counts.get(val, 0) > 0
    ]

    context = {
        "courses": courses,
        "competencies": Competency.objects.all(),
        "levels": Course.Level.choices,
        "competency_facets": competency_facets,
        "level_facets": level_facets,
        "source_facets": source_facets,
        "selected_competency": competency_id,
        "selected_level": level,
        "selected_source": source,
    }
    return render(request, "catalog/course_list.html", context)


@login_required
def recommended(request):
    from django.conf import settings
    from competencies.services import get_gaps

    gaps = get_gaps(request.user)
    gap_scores = {g.competency_id: g.score for g in gaps}
    try:
        raw_picks = recommend(request.user)
    except CourseCatalogUnavailable:
        messages.warning(request, "MongoDB course recommendations are temporarily unavailable.")
        raw_picks = []
    picks = []
    for p in raw_picks:
        score = gap_scores.get(p["course"].competency_id)
        is_high = score is not None and score < 40
        picks.append({
            **p,
            "score": score,
            "priority": "High Priority" if is_high else "Medium Priority",
            "is_high_priority": is_high,
        })

    return render(
        request,
        "catalog/recommended.html",
        {
            "picks": picks,
            "gaps": gaps,
            "threshold": settings.GAP_THRESHOLD,
        },
    )
