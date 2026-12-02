"""Phase 2: AI question generation using Gemini.

Flow:
1. Split material.text into chunks that fit the model's context window.
2. Send each chunk with a strict JSON prompt.
3. Validate every question (4 options, exactly one correct letter, explanation present).
4. Skip duplicates already stored for this material.
5. Save valid questions as DRAFT; the trainer reviews, edits, then approves them.

Environment variable required:  GEMINI_API_KEY  (never hard-code it)
"""

import json
import importlib
import os
import textwrap

from .models import Question

# ── constants ────────────────────────────────────────────────────────────────
_CHUNK_CHARS = 3000          # safe size for a free-tier Gemini call
_VALID_OPTIONS = {"A", "B", "C", "D"}
_VALID_DIFFICULTY = {"easy", "medium", "hard"}

_PROMPT_TEMPLATE = textwrap.dedent("""\
    You are a quiz-question writer. Read the text below and create {count} multiple-choice
    questions that test understanding of the content.

    Rules:
    - Use ONLY information from the provided text.
    - Return a JSON array and nothing else (no markdown fences, no extra keys).
    - Each element must have exactly these keys:
        "question"    : string
        "option_a"    : string
        "option_b"    : string
        "option_c"    : string
        "option_d"    : string
        "correct"     : one of "A", "B", "C", "D"
        "explanation" : string (why the correct answer is right)
        "difficulty"  : one of "easy", "medium", "hard"

    Text:
    {text}
""")


# ── public API ────────────────────────────────────────────────────────────────
def generate_questions(material, count=5):
    """Generate up to `count` draft Question objects for a Material.

    Returns a list of saved Question instances (may be fewer than count if
    validation fails or duplicates are skipped).
    Raises RuntimeError with a user-friendly message on hard failures.
    """
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is not set. Add it to your .env file."
        )

    try:
        genai = importlib.import_module("google.generativeai")
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "google-generativeai is not installed. "
            "Run: pip install google-generativeai"
        ) from exc

    genai.configure(api_key=api_key)
    model = genai.GenerativeModel("gemini-3.8-flash")

    # Split the material text into chunks so we stay within free-tier limits.
    chunks = _chunk_text(material.text, _CHUNK_CHARS)
    saved = []

    # Collect existing question texts to avoid duplicates.
    existing_texts = set(
        material.questions.values_list("text", flat=True)
    )

    for chunk in chunks:
        if len(saved) >= count:
            break
        remaining = count - len(saved)
        prompt = _PROMPT_TEMPLATE.format(count=remaining, text=chunk)

        try:
            response = model.generate_content(prompt)
            raw = response.text
        except Exception as exc:                       # network / quota errors
            raise RuntimeError(f"Gemini API error: {exc}") from exc

        candidates = _parse_and_validate(raw)
        for data in candidates:
            if len(saved) >= count:
                break
            if data["question"] in existing_texts:    # skip duplicates
                continue
            q = Question.objects.create(
                material=material,
                competency=material.competency,
                text=data["question"],
                option_a=data["option_a"],
                option_b=data["option_b"],
                option_c=data["option_c"],
                option_d=data["option_d"],
                correct=data["correct"],
                explanation=data["explanation"],
                difficulty=data.get("difficulty", "medium"),
                status=Question.Status.DRAFT,
            )
            saved.append(q)
            existing_texts.add(q.text)

    return saved


# ── helpers ───────────────────────────────────────────────────────────────────
def _chunk_text(text, size):
    """Split text into non-overlapping chunks of at most `size` characters.

    Tries to split on paragraph boundaries first; falls back to a hard
    character split when a paragraph is itself longer than `size`.
    """
    if not text:
        return []
    paragraphs = text.split("\n")
    chunks, current = [], ""
    for para in paragraphs:
        if len(current) + len(para) + 1 > size and current:
            # Flush the current chunk before starting a new one.
            chunks.append(current.strip())
            current = para
        else:
            current = current + "\n" + para if current else para
    if current.strip():
        chunks.append(current.strip())

    # Hard-split any chunk that is still oversized (e.g. no newlines at all).
    result = []
    for chunk in chunks:
        while len(chunk) > size:
            result.append(chunk[:size])
            chunk = chunk[size:]
        if chunk:
            result.append(chunk)
    return result or [text[:size]]


def _parse_and_validate(raw_text):
    """Parse a JSON array from the model response and validate each item.

    Returns a list of valid question dicts; silently drops invalid ones.
    """
    # Strip accidental markdown code fences the model sometimes adds.
    raw_text = raw_text.strip()
    if raw_text.startswith("```"):
        lines = raw_text.splitlines()
        raw_text = "\n".join(
            line for line in lines if not line.startswith("```")
        ).strip()

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError:
        return []

    if not isinstance(data, list):
        data = [data]           # model returned a single object instead of array

    valid = []
    for item in data:
        if not isinstance(item, dict):
            continue
        if not _item_is_valid(item):
            continue
        valid.append(item)
    return valid


def _item_is_valid(item):
    """Return True only if item passes all schema checks."""
    required = ["question", "option_a", "option_b", "option_c", "option_d",
                "correct", "explanation"]
    for key in required:
        if not isinstance(item.get(key), str) or not item[key].strip():
            return False
    if item["correct"].upper() not in _VALID_OPTIONS:
        return False
    item["correct"] = item["correct"].upper()   # normalise to uppercase
    if "difficulty" in item:
        if item["difficulty"].lower() not in _VALID_DIFFICULTY:
            item["difficulty"] = "medium"
        item["difficulty"] = item["difficulty"].lower()
    return True


_TOPIC_PROMPT_TEMPLATE = textwrap.dedent("""\
    You are a learning-analytics assistant. Group these quiz questions into 2 to 6 concise
    sub-topics based on what each question tests, and count how many the learner got correct.

    Rules:
    - Return a JSON array and nothing else (no markdown fences, no extra keys).
    - Every question must be counted in exactly one topic.
    - Each element must have exactly these keys:
        "topic"   : short topic name (2-5 words)
        "correct" : integer >= 0
        "total"   : integer >= 1

    Quiz title: {title}
    Competency: {competency}
    Questions and learner results:
    {items_json}
""")


def _fallback_topics(attempt, answers, threshold=60):
    """Deterministic topic grouping used when Gemini is unavailable or unconfigured."""
    buckets = {}
    for ans in answers:
        q = ans.question
        label = f"{q.competency.name} ({q.get_difficulty_display()})"
        entry = buckets.setdefault(label, {"topic": label, "correct": 0, "total": 0})
        entry["total"] += 1
        if ans.is_correct:
            entry["correct"] += 1

    topics = []
    for entry in buckets.values():
        pct = round(entry["correct"] * 100 / entry["total"]) if entry["total"] else 0
        topics.append({
            "topic": entry["topic"],
            "correct": entry["correct"],
            "total": entry["total"],
            "percentage": pct,
            "needs_practice": pct < threshold,
        })
    topics.sort(key=lambda t: (not t["needs_practice"], t["percentage"], t["topic"]))
    return topics


def analyze_attempt_topics(attempt, answers, threshold=60):
    """Use Gemini to group a quiz attempt's answers into topic-wise performance.

    Returns (topics, source) where `source` is "ai" or "fallback".
    Never raises: falls back to deterministic grouping if Gemini is unavailable.
    """
    answers = list(answers)
    if not answers:
        return [], "fallback"

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return _fallback_topics(attempt, answers, threshold), "fallback"

    try:
        genai = importlib.import_module("google.generativeai")
    except ModuleNotFoundError:
        return _fallback_topics(attempt, answers, threshold), "fallback"

    payload = [
        {
            "index": idx,
            "question": ans.question.text,
            "is_correct": bool(ans.is_correct),
            "explanation": ans.question.explanation,
        }
        for idx, ans in enumerate(answers, start=1)
    ]
    prompt = _TOPIC_PROMPT_TEMPLATE.format(
        title=attempt.material.title,
        competency=attempt.material.competency.name,
        items_json=json.dumps(payload, ensure_ascii=False),
    )

    try:
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel("gemini-2.5-flash")
        response = model.generate_content(prompt, request_options={"timeout": 8})
        raw = (response.text or "").strip()
    except Exception:
        return _fallback_topics(attempt, answers, threshold), "fallback"

    if raw.startswith("```"):
        raw = "\n".join(line for line in raw.splitlines() if not line.startswith("```")).strip()

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return _fallback_topics(attempt, answers, threshold), "fallback"

    if not isinstance(data, list) or not data:
        return _fallback_topics(attempt, answers, threshold), "fallback"

    topics = []
    for item in data:
        if not isinstance(item, dict):
            continue
        name = str(item.get("topic", "")).strip()
        try:
            total = int(item.get("total", 0))
            correct = int(item.get("correct", 0))
        except (TypeError, ValueError):
            continue
        if not name or total <= 0:
            continue
        correct = max(0, min(correct, total))
        pct = round(correct * 100 / total)
        topics.append({
            "topic": name,
            "correct": correct,
            "total": total,
            "percentage": pct,
            "needs_practice": pct < threshold,
        })

    if not topics:
        return _fallback_topics(attempt, answers, threshold), "fallback"

    topics.sort(key=lambda t: (not t["needs_practice"], t["percentage"], t["topic"]))
    return topics, "ai"

