from django.contrib import admin

from .models import Attempt, AttemptAnswer, Material, Question


class QuestionInline(admin.StackedInline):
    model = Question
    extra = 0


@admin.register(Material)
class MaterialAdmin(admin.ModelAdmin):
    list_display = ("title", "competency", "uploaded_by", "created_at")
    list_filter = ("competency",)
    inlines = [QuestionInline]


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ("text", "material", "competency", "difficulty", "status")
    list_filter = ("status", "difficulty", "competency")
    actions = ["approve"]

    @admin.action(description="Approve selected questions")
    def approve(self, request, queryset):
        queryset.update(status=Question.Status.APPROVED)


class AttemptAnswerInline(admin.TabularInline):
    model = AttemptAnswer
    extra = 0


@admin.register(Attempt)
class AttemptAdmin(admin.ModelAdmin):
    list_display = ("user", "material", "score", "total", "created_at")
    inlines = [AttemptAnswerInline]
