from django.conf import settings
from django.db import models


class Profile(models.Model):
    """Extra details for a user. The role itself (Learner / Trainer) is a Django Group."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    designation = models.CharField(max_length=100, blank=True)
    department = models.CharField(max_length=100, blank=True)

    def __str__(self):
        return f"Profile of {self.user.username}"
