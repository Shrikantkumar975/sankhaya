from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.core.mail import EmailMessage
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from config.mongo import log_activity

from .forms import ContactForm, RegisterForm
from .roles import is_trainer


def home(request):
    """Landing page for visitors; logged-in users go to the page for their role."""
    if not request.user.is_authenticated:
        from assessments.models import Material
        from catalog.models import Course
        from competencies.models import Competency

        return render(request, "landing.html", {
            "competency_count": Competency.objects.count(),
            "course_count": Course.objects.count(),
            "quiz_count": Material.objects.filter(questions__status="approved").distinct().count(),
        })
    if is_trainer(request.user):
        return redirect("assessments:trainer_dashboard")
    return redirect("competencies:my_skills")


def register(request):
    if request.user.is_authenticated:
        return redirect("accounts:home")
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Your account is ready. Welcome to Sankhaya.")
            return redirect("accounts:home")  # POST-redirect-GET (Unit IV)
    else:
        form = RegisterForm()
    return render(request, "accounts/register.html", {"form": form})


def set_theme(request, theme):
    """Cookie demo (Unit VI): remember light/dark mode in the browser for 30 days."""
    if theme not in ("light", "dark"):
        raise Http404("Unknown theme")
    next_url = request.GET.get("next", "/")
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        next_url = "/"
    response = redirect(next_url)
    response.set_cookie("theme", theme, max_age=60 * 60 * 24 * 30)
    return response


def about(request):
    """Public About page describing Sankhaya's mission and capabilities."""
    return render(request, "accounts/about.html")


def contact(request):
    """Public Contact page allowing anyone to email the site administrator."""
    initial = {}
    if request.user.is_authenticated:
        initial = {
            "name": request.user.get_full_name() or request.user.username,
            "email": request.user.email,
        }

    if request.method == "POST":
        form = ContactForm(request.POST)
        if form.is_valid():
            cd = form.cleaned_data
            body = (
                f"From: {cd['name']} <{cd['email']}>\n"
                f"User: {request.user.username if request.user.is_authenticated else 'Guest'}\n\n"
                f"{cd['message']}"
            )
            email = EmailMessage(
                subject=f"[Sankhaya Contact] {cd['subject']}",
                body=body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[settings.ADMIN_CONTACT_EMAIL],
                reply_to=[cd["email"]],
            )
            try:
                email.send(fail_silently=False)
            except Exception:
                messages.error(
                    request,
                    "Could not send your message right now. Please check email settings or try again later.",
                )
            else:
                log_activity(request.user, "contact_message_sent", {"subject": cd["subject"]})
                messages.success(request, "Your message has been sent to the administrator.")
                return redirect("accounts:contact")
    else:
        form = ContactForm(initial=initial)

    return render(
        request,
        "accounts/contact.html",
        {
            "form": form,
            "admin_email": settings.ADMIN_CONTACT_EMAIL,
        },
    )
