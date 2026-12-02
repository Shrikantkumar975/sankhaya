from django.contrib import admin

from .models import Course


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ("title", "competency", "level", "source", "duration_hours")
    list_filter = ("competency", "level", "source")
    search_fields = ("title",)
