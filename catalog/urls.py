from django.urls import path

from . import views

app_name = "catalog"

urlpatterns = [
    path("", views.course_list, name="course_list"),
    path("recommended/", views.recommended, name="recommended"),
]
