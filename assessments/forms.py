from django import forms
from django.conf import settings

from accounts.forms import TailwindMixin

from .models import Material, Question

ALLOWED_EXTENSIONS = (".pdf", ".txt")


class MaterialForm(TailwindMixin, forms.ModelForm):
    class Meta:
        model = Material
        fields = ["title", "competency", "file", "text"]
        widgets = {"text": forms.Textarea(attrs={"rows": 6})}
        labels = {"file": "PDF or text file", "text": "Or paste the text"}

    def clean_file(self):
        uploaded = self.cleaned_data.get("file")
        if uploaded:
            if not uploaded.name.lower().endswith(ALLOWED_EXTENSIONS):
                raise forms.ValidationError("Only PDF and TXT files are accepted.")
            if uploaded.size > settings.MAX_UPLOAD_MB * 1024 * 1024:
                raise forms.ValidationError(f"The file is larger than {settings.MAX_UPLOAD_MB} MB.")
        return uploaded

    def clean(self):
        data = super().clean()
        if not data.get("file") and not (data.get("text") or "").strip():
            raise forms.ValidationError("Upload a PDF or TXT file, or paste some text.")
        return data


class QuestionForm(TailwindMixin, forms.ModelForm):
    """Used by trainers to edit individual questions on the review page."""

    class Meta:
        model = Question
        fields = [
            "text", "option_a", "option_b", "option_c", "option_d",
            "correct", "explanation", "difficulty", "status",
        ]
        widgets = {
            "text": forms.Textarea(attrs={"rows": 3}),
            "explanation": forms.Textarea(attrs={"rows": 3}),
        }
        labels = {
            "text": "Question",
            "option_a": "Option A",
            "option_b": "Option B",
            "option_c": "Option C",
            "option_d": "Option D",
            "correct": "Correct answer",
        }
