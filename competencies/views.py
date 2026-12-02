from collections import OrderedDict

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from catalog.adapter import CourseCatalogUnavailable
from catalog.services import recommend

from .models import Competency
from .services import get_gaps, skill_table


def _build_domain_stats(table):
    """Group skill_table rows by domain and compute per-domain averages for the radar chart."""
    domains = OrderedDict()
    for code, label in Competency.Domain.choices:
        domains[code] = {
            "code": code,
            "label": label,
            "rows": [],
            "assessed": 0,
            "total": 0,
            "avg": 0.0,
        }

    for row in table:
        code = row["competency"].domain
        if code not in domains:
            continue
        entry = domains[code]
        entry["rows"].append(row)
        entry["total"] += 1
        if row["score"] is not None:
            entry["assessed"] += 1

    for entry in domains.values():
        scores = [r["score"] for r in entry["rows"] if r["score"] is not None]
        entry["avg"] = round(sum(scores) / len(scores), 1) if scores else 0.0

    return list(domains.values())


def _radar_points(domain_stats, cx=120, cy=115, max_r=78):
    """Compute SVG polygon points for 4 axes (top, right, bottom, left)."""
    # 4 axes: Top (0, -1), Right (1, 0), Bottom (0, 1), Left (-1, 0)
    dirs = [(0, -1), (1, 0), (0, 1), (-1, 0)]
    pts = []
    for idx, entry in enumerate(domain_stats[:4]):
        dx, dy = dirs[idx]
        # Minimum visible radius of 6% when 0 so the polygon center is neat
        pct = max(entry["avg"], 4.0) / 100.0
        r = max_r * pct
        pts.append(f"{cx + dx * r:.1f},{cy + dy * r:.1f}")
    return " ".join(pts)


@login_required
def my_skills(request):
    from assessments.models import Attempt

    table = skill_table(request.user)
    gaps = get_gaps(request.user)
    assessed_scores = [row["score"] for row in table if row["score"] is not None]
    assessed_count = len(assessed_scores)
    avg_score = round(sum(assessed_scores) / assessed_count, 1) if assessed_count else None

    user_attempts = Attempt.objects.filter(user=request.user)
    attempt_count = user_attempts.count()
    recent_attempts = user_attempts.select_related("material")[:5]

    domain_stats = _build_domain_stats(table)
    radar_polygon = _radar_points(domain_stats)

    try:
        recs = recommend(request.user, limit=3)
    except CourseCatalogUnavailable:
        messages.warning(request, "MongoDB course recommendations are temporarily unavailable.")
        recs = []
    recommended_cards = [{"course": r["course"], "reason": r["reason"]} for r in recs]

    context = {
        "table": table,
        "gaps": gaps,
        "threshold": settings.GAP_THRESHOLD,
        "assessed_count": assessed_count,
        "total_competencies": len(table),
        "avg_score": avg_score,
        "attempt_count": attempt_count,
        "gap_count": len(gaps),
        "recent_attempts": recent_attempts,
        "last_attempt_id": request.session.get("last_attempt_id"),
        "domain_stats": domain_stats,
        "radar_polygon": radar_polygon,
        "recommended_cards": recommended_cards,
    }
    return render(request, "competencies/dashboard.html", context)
