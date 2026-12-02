"""Unit IV: forms, validation and CSRF-protected POST handling."""
from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import Group, User

from .models import Profile
from .roles import LEARNER, TRAINER


class TailwindMixin:
    """Adds shared Tailwind component classes to every form widget."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                css = "field-checkbox"
            elif isinstance(widget, forms.Select):
                css = "field-select"
            else:
                css = "field-control"
            widget.attrs["class"] = f"{widget.attrs.get('class', '')} {css}".strip()


class LoginForm(TailwindMixin, AuthenticationForm):
    pass


class RegisterForm(TailwindMixin, UserCreationForm):
    email = forms.EmailField()
    role = forms.ChoiceField(choices=[("", "Select your role"), (LEARNER, "Learner"), (TRAINER, "Trainer")])

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        placeholders = {
            "username": "Choose a username",
            "email": "name@example.com",
            "password1": "Create a password",
            "password2": "Confirm your password",
        }
        for field_name, placeholder in placeholders.items():
            self.fields[field_name].widget.attrs["placeholder"] = placeholder

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("This email is already registered. Try logging in instead.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        if commit:
            user.save()
            group, _ = Group.objects.get_or_create(name=self.cleaned_data["role"])
            user.groups.add(group)
            Profile.objects.create(user=user)
        return user


class ContactForm(TailwindMixin, forms.Form):
    name = forms.CharField(
        max_length=120,
        label="Your name",
        widget=forms.TextInput(attrs={"placeholder": "Enter your full name"}),
    )
    email = forms.EmailField(
        label="Your email",
        widget=forms.EmailInput(attrs={"placeholder": "name@example.com"}),
    )
    subject = forms.CharField(
        max_length=160,
        label="Subject",
        widget=forms.TextInput(attrs={"placeholder": "How can we help?"}),
    )
    message = forms.CharField(
        label="Message",
        widget=forms.Textarea(attrs={"rows": 5, "placeholder": "Write your message to the administrator..."}),
    )
