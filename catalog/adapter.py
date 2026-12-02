"""Course adapter.

Course recommendations are sourced only from MongoDB's `courses` collection.
"""
import logging
from types import SimpleNamespace

from config.mongo import PyMongoError, get_db

from .models import Course

logger = logging.getLogger(__name__)


class CourseCatalogUnavailable(RuntimeError):
    """Raised when the MongoDB course catalogue cannot be queried."""


class MongoCourseAdapter:
    """Read courses from MongoDB `courses` collection while matching Course attributes."""

    _LEVEL_LABELS = dict(Course.Level.choices)
    _SOURCE_LABELS = dict(Course.Source.choices)

    def __init__(self, db):
        self.db = db

    def _to_course_obj(self, doc, competency):
        raw_level = str(doc.get("level", Course.Level.BEGINNER)).strip()
        level_map = {"beginner": "BEG", "intermediate": "INT", "advanced": "ADV"}
        level = level_map.get(raw_level.lower(), raw_level)

        raw_source = str(doc.get("source", Course.Source.IGOT)).strip()
        source = "NSSTA" if "nssta" in raw_source.lower() else ("IGOT" if "igot" in raw_source.lower() else raw_source)

        hours = doc.get("duration_hours")
        if hours is None:
            mins = doc.get("duration_minutes") or 0
            hours = max(1, round(mins / 60)) if mins else 2

        return SimpleNamespace(
            pk=str(doc.get("_id", "")),
            title=doc.get("title", ""),
            description=doc.get("description") or doc.get("provider", ""),
            competency=competency,
            competency_id=competency.pk,
            level=level,
            source=source,
            duration_hours=hours,
            link=doc.get("link", ""),
            get_level_display=lambda lv=level: self._LEVEL_LABELS.get(lv, lv),
            get_source_display=lambda src=source: self._SOURCE_LABELS.get(src, src),
        )

    def all_courses(self):
        from competencies.models import Competency

        comp_map = {c.pk: c for c in Competency.objects.all()}
        results = []
        for doc in self.db["courses"].find({}).sort([("competency_id", 1), ("title", 1)]):
            comp = comp_map.get(doc.get("competency_id"))
            if comp is not None:
                results.append(self._to_course_obj(doc, comp))
        return results

    def courses_for(self, competency, level=None):
        query = {"competency_id": competency.pk}
        if level:
            query["level"] = level
        try:
            docs = self.db["courses"].find(query).sort([("level", 1), ("title", 1)])
            return [self._to_course_obj(doc, competency) for doc in docs]
        except PyMongoError as exc:
            logger.warning("MongoDB course lookup failed: %s", exc)
            raise CourseCatalogUnavailable("MongoDB course catalogue is unavailable.") from exc


def get_adapter():
    db = get_db()
    if db is None:
        return None
    try:
        if db["courses"].count_documents({}, limit=1) > 0:
            return MongoCourseAdapter(db)
    except PyMongoError as exc:
        logger.warning("MongoDB course catalogue check failed: %s", exc)
        raise CourseCatalogUnavailable("MongoDB course catalogue is unavailable.") from exc
    return None
