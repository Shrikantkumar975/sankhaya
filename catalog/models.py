from django.db import models

from competencies.models import Competency


class Course(models.Model):
    """A course in the sample iGOT / NSSTA catalogue (sample data, not real listings)."""

    class Level(models.TextChoices):
        BEGINNER = "BEG", "Beginner"
        INTERMEDIATE = "INT", "Intermediate"
        ADVANCED = "ADV", "Advanced"

    class Source(models.TextChoices):
        IGOT = "IGOT", "iGOT Karmayogi (sample)"
        NSSTA = "NSSTA", "NSSTA / TPAC (sample)"

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    competency = models.ForeignKey(Competency, on_delete=models.CASCADE, related_name="courses")
    level = models.CharField(max_length=3, choices=Level.choices, default=Level.BEGINNER)
    source = models.CharField(max_length=5, choices=Source.choices, default=Source.IGOT)
    duration_hours = models.PositiveSmallIntegerField(default=2)
    link = models.URLField(blank=True)

    class Meta:
        ordering = ["competency", "level", "title"]

    def __str__(self):
        return self.title
