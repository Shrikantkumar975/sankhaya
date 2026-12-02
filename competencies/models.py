from django.conf import settings
from django.db import models


class Competency(models.Model):
    class Domain(models.TextChoices):
        STATISTICAL = "STAT", "Statistical"
        TECHNICAL = "TECH", "Technical"
        DIGITAL = "DIGI", "Digital governance"
        BEHAVIOURAL = "BEHV", "Behavioural"

    name = models.CharField(max_length=100, unique=True)
    domain = models.CharField(max_length=4, choices=Domain.choices)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["id"]
        verbose_name_plural = "competencies"

    def __str__(self):
        return self.name


class UserCompetency(models.Model):
    """Running totals of a learner's answers for one competency."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="competency_scores")
    competency = models.ForeignKey(Competency, on_delete=models.CASCADE, related_name="user_scores")
    correct = models.PositiveIntegerField(default=0)
    asked = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = [("user", "competency")]
        verbose_name_plural = "user competencies"

    @property
    def score(self):
        """Percentage 0-100, or None if the learner has not been assessed yet."""
        if self.asked == 0:
            return None
        return round(self.correct * 100 / self.asked, 1)

    def __str__(self):
        return f"{self.user.username} - {self.competency.name}: {self.score}"
