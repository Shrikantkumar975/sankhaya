from django.urls import path

from . import views

app_name = "assessments"

urlpatterns = [
    # trainer
    path("trainer/", views.trainer_home, name="trainer_home"),
    path("trainer/dashboard/", views.trainer_dashboard, name="trainer_dashboard"),
    path("upload/", views.upload_material, name="upload_material"),
    path("material/<int:pk>/delete/", views.delete_material, name="delete_material"),
    path("material/<int:pk>/", views.material_detail, name="material_detail"),
    path("material/<int:pk>/generate/", views.generate, name="generate"),
    path("material/<int:pk>/approve/", views.approve_all, name="approve_all"),
    path("material/<int:pk>/approve-selected/", views.approve_selected, name="approve_selected"),
    path("material/<int:pk>/question/<int:qpk>/edit/", views.edit_question, name="edit_question"),
    path("material/<int:pk>/question/<int:qpk>/delete/", views.delete_question, name="delete_question"),
    # learner
    path("quizzes/", views.quiz_list, name="quiz_list"),
    path("quiz/<int:pk>/", views.take_quiz, name="take_quiz"),
    path("result/<int:pk>/", views.quiz_result, name="quiz_result"),
]
