from django.contrib import admin

from .models import Competency, UserCompetency


@admin.register(Competency)
class CompetencyAdmin(admin.ModelAdmin):
    list_display = ("name", "domain")
    list_filter = ("domain",)
    search_fields = ("name",)


@admin.register(UserCompetency)
class UserCompetencyAdmin(admin.ModelAdmin):
    list_display = ("user", "competency", "correct", "asked")
    list_filter = ("competency",)
