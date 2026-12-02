from django.conf import settings
from django.db import models

from competencies.models import Competency


class Material(models.Model):
    """Learning material uploaded by a trainer. Its approved questions form a quiz."""

    title = models.CharField(max_length=200)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="materials")
    competency = models.ForeignKey(Competency, on_delete=models.PROTECT, related_name="materials")
    file = models.FileField(upload_to="materials/", blank=True)
    text = models.TextField(blank=True, help_text="Extracted from the file, or pasted by the trainer.")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    def approved_questions(self):
        return self.questions.filter(status=Question.Status.APPROVED)


class Question(models.Model):
    class Option(models.TextChoices):
        A = "A", "A"
        B = "B", "B"
        C = "C", "C"
        D = "D", "D"

    class Difficulty(models.TextChoices):
        EASY = "easy", "Easy"
        MEDIUM = "medium", "Medium"
        HARD = "hard", "Hard"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        APPROVED = "approved", "Approved"

    material = models.ForeignKey(Material, on_delete=models.CASCADE, related_name="questions")
    competency = models.ForeignKey(Competency, on_delete=models.PROTECT, related_name="questions")
    text = models.TextField()
    option_a = models.CharField(max_length=300)
    option_b = models.CharField(max_length=300)
    option_c = models.CharField(max_length=300)
    option_d = models.CharField(max_length=300)
    correct = models.CharField(max_length=1, choices=Option.choices)
    explanation = models.TextField()
    difficulty = models.CharField(max_length=6, choices=Difficulty.choices, default=Difficulty.MEDIUM)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.text[:60]

    @property
    def options(self):
        return [("A", self.option_a), ("B", self.option_b), ("C", self.option_c), ("D", self.option_d)]


class Attempt(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="attempts")
    material = models.ForeignKey(Material, on_delete=models.CASCADE, related_name="attempts")
    score = models.PositiveSmallIntegerField()
    total = models.PositiveSmallIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def percentage(self):
        return round(self.score * 100 / self.total) if self.total else 0

    def __str__(self):
        return f"{self.user.username}: {self.score}/{self.total} on {self.material.title}"


class AttemptAnswer(models.Model):
    attempt = models.ForeignKey(Attempt, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="answers")
    selected = models.CharField(max_length=1, blank=True)  # blank = not answered
    is_correct = models.BooleanField(default=False)

    def __str__(self):
        return f"Answer to Q{self.question_id}: {self.selected or '-'}"
