from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.shortcuts import render

from competencies.models import Competency

from .adapter import CourseCatalogUnavailable
from .models import Course
from .services import recommend


@login_required
def course_list(request):
    """Browse the catalogue (MongoDB when populated, else SQLite sample)."""
    from collections import Counter
    from .adapter import get_adapter

    all_courses = get_adapter().all_courses()
    courses = all_courses
    competency_id = request.GET.get("competency", "")
    level = request.GET.get("level", "")
    source = request.GET.get("source", "")
    if competency_id.isdigit():
        cid = int(competency_id)
        courses = [c for c in courses if c.competency_id == cid]
    if level in Course.Level.values:
        courses = [c for c in courses if c.level == level]
    if source in Course.Source.values:
        courses = [c for c in courses if c.source == source]

    comp_counts = Counter(c.competency_id for c in all_courses)
    competency_facets = []
    for comp in Competency.objects.order_by("name"):
        cnt = comp_counts.get(comp.pk, 0)
        if cnt > 0:
            comp.course_count = cnt
            competency_facets.append(comp)

    level_counts = Counter(c.level for c in all_courses)
    level_facets = [
        {"value": val, "label": label, "count": level_counts.get(val, 0)}
        for val, label in Course.Level.choices
        if level_counts.get(val, 0) > 0
    ]
    source_counts = Counter(c.source for c in all_courses)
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
