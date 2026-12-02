import re

from pypdf import PdfReader
from pypdf.errors import PyPdfError


def extract_text(uploaded):
    """Return clean text from an uploaded PDF or TXT file. Raises ValueError with a friendly message."""
    name = uploaded.name.lower()
    try:
        if name.endswith(".txt"):
            raw = uploaded.read().decode("utf-8", errors="ignore")
        else:
            reader = PdfReader(uploaded)
            raw = "\n".join((page.extract_text() or "") for page in reader.pages)
    except (PyPdfError, OSError, ValueError):
        raise ValueError("The file could not be read. Check that it is a valid PDF or TXT file.")
    finally:
        uploaded.seek(0)  # so Django can still save the file afterwards

    text = re.sub(r"[ \t]+", " ", raw)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise ValueError("No readable text found. Please upload a text-based PDF, not a scanned image.")
    return text


def feedback_for(percentage):
    if percentage >= 80:
        return "Excellent work. You know this topic well."
    if percentage >= 50:
        return "Good effort. Revise the questions you missed."
    return "This topic needs more practice. Read the explanations and try again."
