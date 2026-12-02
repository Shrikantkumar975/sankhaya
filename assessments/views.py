from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from competencies.services import update_scores
from config.mongo import log_activity, log_llm_generation, save_material_extraction

from .forms import MaterialForm, QuestionForm
from .llm import analyze_attempt_topics, generate_questions
from .models import Attempt, AttemptAnswer, Material, Question
from .services import extract_text, feedback_for

trainer_only = permission_required("assessments.add_material", raise_exception=True)  # 403 for learners


# ---------------------------------------------------------------- trainer side
@trainer_only
def trainer_dashboard(request):
    materials = (
        Material.objects.filter(uploaded_by=request.user)
        .select_related("competency")
        .annotate(
            n_questions=Count("questions"),
            n_approved=Count("questions", filter=Q(questions__status=Question.Status.APPROVED)),
        )
        .order_by("-created_at")
    )
    material_list = list(materials)
    material_count = len(material_list)
    total_questions = sum(m.n_questions for m in material_list)
    approved_questions = sum(m.n_approved for m in material_list)
    pending_questions = total_questions - approved_questions

    return render(
        request,
        "assessments/trainer_dashboard.html",
        {
            "material_count": material_count,
            "total_questions": total_questions,
            "approved_questions": approved_questions,
            "pending_questions": pending_questions,
            "recent_materials": material_list[:5],
        },
    )


@trainer_only
def trainer_home(request):
    from catalog.models import Course

    materials_qs = (
        Material.objects.filter(uploaded_by=request.user)
        .select_related("competency")
        .annotate(
            n_questions=Count("questions"),
            n_approved=Count("questions", filter=Q(questions__status=Question.Status.APPROVED)),
        )
        .order_by("-created_at")
    )

    materials = []
    approved_materials = 0
    pending_materials = 0
    available_types = set()

    for m in materials_qs:
        fname = (m.file.name or "").lower()
        if fname.endswith(".pdf"):
            m.material_type = "PDF"
        elif fname.endswith(".docx") or fname.endswith(".doc"):
            m.material_type = "DOCX"
        elif fname.endswith(".txt"):
            m.material_type = "TXT"
        else:
            m.material_type = "Text"
        available_types.add(m.material_type)

        is_approved = m.n_questions > 0 and m.n_approved == m.n_questions
        m.is_approved_status = is_approved
        if is_approved:
            approved_materials += 1
        else:
            pending_materials += 1
        materials.append(m)

    return render(
        request,
        "assessments/trainer_home.html",
        {
            "materials": materials,
            "total_materials": len(materials),
            "approved_materials": approved_materials,
            "pending_materials": pending_materials,
            "course_count": Course.objects.count(),
            "available_types": sorted(available_types),
        },
    )


@trainer_only
def upload_material(request):
    if request.method == "POST":
        form = MaterialForm(request.POST, request.FILES)
        if form.is_valid():
            material = form.save(commit=False)
            material.uploaded_by = request.user
            uploaded = form.cleaned_data.get("file")
            try:
                if uploaded and not material.text.strip():
                    material.text = extract_text(uploaded)
            except ValueError as error:
                form.add_error(None, str(error))
            else:
                material.save()
                save_material_extraction(
                    material,
                    file_name=uploaded.name if uploaded else "",
                    file_size_bytes=uploaded.size if uploaded else 0,
                    text=material.text,
                )
                log_activity(request.user, "material_uploaded", {
                    "material_id": material.pk,
                    "competency_id": material.competency_id,
                    "title": material.title,
                })
                messages.success(request, "Material saved. You can now generate questions.")
                return redirect("assessments:material_detail", pk=material.pk)
    else:
        form = MaterialForm()
    return render(request, "assessments/upload.html", {
        "form": form,
        "max_upload_mb": settings.MAX_UPLOAD_MB,
    })


@trainer_only
def material_detail(request, pk):
    import os

    material = get_object_or_404(Material, pk=pk, uploaded_by=request.user)
    questions = list(material.questions.select_related("competency").order_by("id"))
    total_questions = len(questions)
    approved_count = sum(1 for q in questions if q.status == Question.Status.APPROVED)
    draft_count = total_questions - approved_count
    approved_pct = round(approved_count * 100 / total_questions) if total_questions else 0

    file_name = os.path.basename(material.file.name) if material.file else ""
    lower_name = file_name.lower()
    if lower_name.endswith(".pdf"):
        file_badge = "PDF"
        source_label = "PDF converted to searchable text"
    elif lower_name.endswith(".txt"):
        file_badge = "TXT"
        source_label = "Text file imported"
    else:
        file_badge = "TEXT"
        source_label = "Pasted learning material"

    context = {
        "material": material,
        "questions": questions,
        "preview": material.text[:600],
        "word_count": len(material.text.split()),
        "total_questions": total_questions,
        "approved_count": approved_count,
        "draft_count": draft_count,
        "approved_pct": approved_pct,
        "file_name": file_name or "Pasted text",
        "file_badge": file_badge,
        "source_label": source_label,
        "has_extracted_text": bool(material.text.strip()),
    }
    return render(request, "assessments/material_detail.html", context)


@trainer_only
@require_POST
def delete_material(request, pk):
    material = get_object_or_404(Material, pk=pk, uploaded_by=request.user)
    file_name = material.file.name
    file_storage = material.file.storage
    material.delete()
    if file_name:
        transaction.on_commit(lambda: file_storage.delete(file_name))
    messages.success(request, "Material and its questions deleted.")
    return redirect("assessments:trainer_home")


@trainer_only
@require_POST
def generate(request, pk):
    material = get_object_or_404(Material, pk=pk, uploaded_by=request.user)
    try:
        saved = generate_questions(material)
        log_llm_generation(
            material,
            request.user,
            status="success" if saved else "empty",
            generated_count=len(saved),
        )
        if saved:
            log_activity(request.user, "questions_generated", {
                "material_id": material.pk,
                "count": len(saved),
            })
            messages.success(request, f"{len(saved)} draft question(s) generated. Review and approve them below.")
        else:
            messages.warning(request, "No valid questions were generated. Try adding more text to the material.")
    except RuntimeError as exc:
        log_llm_generation(material, request.user, status="error", error_message=str(exc))
        messages.error(request, str(exc))
    return redirect("assessments:material_detail", pk=material.pk)


@trainer_only
def edit_question(request, pk, qpk):
    """Edit a single draft or approved question that belongs to this trainer's material."""
    material = get_object_or_404(Material, pk=pk, uploaded_by=request.user)
    question = get_object_or_404(Question, pk=qpk, material=material)
    if request.method == "POST":
        form = QuestionForm(request.POST, instance=question)
        if form.is_valid():
            form.save()
            messages.success(request, "Question updated.")
            return redirect("assessments:material_detail", pk=material.pk)
    else:
        form = QuestionForm(instance=question)
    return render(request, "assessments/edit_question.html", {
        "form": form,
        "material": material,
        "question": question,
    })


@trainer_only
@require_POST
def delete_question(request, pk, qpk):
    """Delete a question that belongs to this trainer's material."""
    material = get_object_or_404(Material, pk=pk, uploaded_by=request.user)
    question = get_object_or_404(Question, pk=qpk, material=material)
    question.delete()
    messages.success(request, "Question deleted.")
    return redirect("assessments:material_detail", pk=material.pk)


@trainer_only
@require_POST
def approve_all(request, pk):
    material = get_object_or_404(Material, pk=pk, uploaded_by=request.user)
    updated = material.questions.filter(status=Question.Status.DRAFT).update(status=Question.Status.APPROVED)
    log_activity(request.user, "questions_approved", {
        "material_id": material.pk,
        "approved_count": updated,
    })
    messages.success(request, f"{updated} question(s) approved. Learners can now take this quiz.")
    return redirect("assessments:material_detail", pk=material.pk)


@trainer_only
@require_POST
def approve_selected(request, pk):
    material = get_object_or_404(Material, pk=pk, uploaded_by=request.user)
    raw_ids = request.POST.getlist("question_ids")
    selected_ids = [int(qid) for qid in raw_ids if qid.isdigit()]
    if not selected_ids:
        messages.warning(request, "Select at least one question to approve.")
        return redirect("assessments:material_detail", pk=material.pk)

    updated = material.questions.filter(pk__in=selected_ids, status=Question.Status.DRAFT).update(
        status=Question.Status.APPROVED
    )
    log_activity(request.user, "questions_approved", {
        "material_id": material.pk,
        "approved_count": updated,
        "selected_ids": selected_ids,
    })
    if updated:
        messages.success(request, f"{updated} selected question(s) approved. Learners can now take this quiz.")
    else:
        messages.info(request, "Selected questions are already approved.")
    return redirect("assessments:material_detail", pk=material.pk)


# ---------------------------------------------------------------- learner side
@login_required
def quiz_list(request):
    from django.conf import settings

    threshold = settings.GAP_THRESHOLD
    quizzes = list(
        Material.objects.annotate(
            n_questions=Count("questions", filter=Q(questions__status=Question.Status.APPROVED))
        )
        .filter(n_questions__gt=0)
        .select_related("competency")
    )

    # Latest attempt per material for this learner (Attempt.Meta.ordering is -created_at)
    latest_by_material = {}
    for attempt in Attempt.objects.filter(user=request.user).order_by("-created_at"):
        latest_by_material.setdefault(attempt.material_id, attempt)

    quiz_items = []
    completed_scores = []
    passed_count = 0
    for quiz in quizzes:
        latest = latest_by_material.get(quiz.pk)
        is_completed = latest is not None
        is_passed = is_completed and latest.percentage >= threshold
        if is_completed:
            completed_scores.append(latest.percentage)
        if is_passed:
            passed_count += 1
        quiz_items.append({
            "quiz": quiz,
            "latest_attempt": latest,
            "is_completed": is_completed,
            "is_passed": is_passed,
        })

    all_count = len(quiz_items)
    completed_count = len(completed_scores)
    pending_count = all_count - completed_count
    avg_score = round(sum(completed_scores) / completed_count) if completed_count else None

    return render(
        request,
        "assessments/quiz_list.html",
        {
            "quizzes": quizzes,
            "quiz_items": quiz_items,
            "all_count": all_count,
            "pending_count": pending_count,
            "completed_count": completed_count,
            "passed_count": passed_count,
            "avg_score": avg_score,
            "threshold": threshold,
        },
    )


@login_required
def take_quiz(request, pk):
    material = get_object_or_404(Material, pk=pk)
    questions = list(material.approved_questions().select_related("competency"))
    if not questions:
        messages.warning(request, "This quiz has no approved questions yet.")
        return redirect("assessments:quiz_list")

    if request.method == "POST":
        chosen = {q.pk: request.POST.get(f"q_{q.pk}", "") for q in questions}
        if not any(chosen.values()):
            messages.warning(request, "You have not answered any question. Pick at least one answer.")
            return redirect("assessments:take_quiz", pk=material.pk)

        graded = [(q, chosen[q.pk], chosen[q.pk] == q.correct) for q in questions]
        with transaction.atomic():
            attempt = Attempt.objects.create(
                user=request.user,
                material=material,
                score=sum(1 for _, _, ok in graded if ok),
                total=len(graded),
            )
            AttemptAnswer.objects.bulk_create(
                AttemptAnswer(attempt=attempt, question=q, selected=sel, is_correct=ok) for q, sel, ok in graded
            )
            update_scores(request.user, [(q.competency, ok) for q, _, ok in graded])
        request.session["last_attempt_id"] = attempt.pk  # session demo (Unit VI)
        log_activity(request.user, "quiz_submitted", {
            "material_id": material.pk,
            "attempt_id": attempt.pk,
            "score": attempt.score,
            "total": attempt.total,
            "percentage": attempt.percentage,
        })
        return redirect("assessments:quiz_result", pk=attempt.pk)

    return render(request, "assessments/take_quiz.html", {"material": material, "questions": questions})


@login_required
def quiz_result(request, pk):
    attempt = get_object_or_404(Attempt, pk=pk, user=request.user)  # users only see their own results
    answers = list(attempt.answers.select_related("question", "question__competency").order_by("id"))

    correct_count = sum(1 for a in answers if a.is_correct)
    unanswered_count = sum(1 for a in answers if not a.selected)
    incorrect_count = len(answers) - correct_count

    cache_key = f"attempt_topics_{attempt.pk}"
    cached = request.session.get(cache_key)
    if cached and isinstance(cached, dict) and "topics" in cached:
        topics = cached["topics"]
        topic_source = cached.get("source", "fallback")
    else:
        topics, topic_source = analyze_attempt_topics(
            attempt, answers, threshold=settings.GAP_THRESHOLD
        )
        request.session[cache_key] = {"topics": topics, "source": topic_source}

    context = {
        "attempt": attempt,
        "answers": answers,
        "feedback": feedback_for(attempt.percentage),
        "correct_count": correct_count,
        "incorrect_count": incorrect_count,
        "unanswered_count": unanswered_count,
        "topics": topics,
        "topic_source": topic_source,
        "threshold": settings.GAP_THRESHOLD,
    }
    return render(request, "assessments/result.html", context)
