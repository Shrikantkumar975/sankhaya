from django.urls import path

from . import views

app_name = "competencies"

urlpatterns = [
    path("", views.my_skills, name="my_skills"),
]
