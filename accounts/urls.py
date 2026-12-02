from django.contrib.auth import views as auth_views
from django.urls import path

from . import views
from .forms import LoginForm

app_name = "accounts"

urlpatterns = [
    path("", views.home, name="home"),
    path("register/", views.register, name="register"),
    path(
        "login/",
        auth_views.LoginView.as_view(template_name="accounts/login.html", authentication_form=LoginForm),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),  # POST only in Django 5
    path("theme/<str:theme>/", views.set_theme, name="set_theme"),    # URL parameter (Unit II)
    path("about/", views.about, name="about"),
    path("contact/", views.contact, name="contact"),
]
