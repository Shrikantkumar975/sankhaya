# Sankhaya: execution plan

Marks: Functionality 6, UI 6, Database design and models 5, Presentation and viva 8, Report 5 (30 in total).
The viva carries the most marks, so the rule for every phase is: **do not keep code you cannot explain.**

## Phases

| Phase | Work | Syllabus units | Marks it supports |
|---|---|---|---|
| 0. Starter (this download) | Project and 4 apps, models and migrations, admin, login with roles, base layout, seed data, working quiz flow on demo data, 23 tests | I, II, III, V, VI | Database, part of Functionality |
| 1. Make it yours | Run it, read every file, set up Git and GitHub, create a superuser, replace the 24 sample courses with real public course titles and links, adjust competency descriptions | I, V | Database, Viva |
| 2. Trainer flow and AI | Build `assessments/llm.py` (Gemini free tier), validate the JSON, save draft questions, add edit/delete on the review page, loading message, tests with a mocked LLM | II, IV | Functionality |
| 3. Learner flow and UI polish | Improve My Skills and results pages, test on a phone-sized screen, empty states and messages, check keyboard use and contrast, dark mode check | III | UI |
| 4. Quality | More tests, run with `DEBUG=0` to check the 404/403/500 pages, tidy code and comments, final demo data | III (debugging, testing) | Functionality, Viva |
| 5. Report and viva | Update the SRS with screenshots, ER diagram and test results, write the demo script, practise the viva questions below | all | Report, Viva |

Work in this order. Phase 2 is the heaviest and carries the "AI" part of the idea, but the project is complete without it because the demo questions already run the whole loop.

## Definition of done, by rubric

- **Functionality (6):** register and log in as each role; trainer uploads a PDF and gets approved questions; learner takes the quiz, sees score and explanations; My Skills shows scores and gaps; courses are recommended for gaps; permissions block learners from trainer pages.
- **UI (6):** consistent layout from `base.html`, works on a phone, clear error and empty messages, dark mode, no broken pages.
- **Database design and models (5):** ER diagram, every foreign key has a reason for its `on_delete`, uniqueness rules (`unique_together` on user and competency), migrations committed, admin shows all models.
- **Viva (8):** answer the questions below without opening the code.
- **Report (5):** the SRS, plus screenshots, ER diagram and test results.

## Where each syllabus topic lives (use this in the viva)

| Syllabus topic | Where to find it |
|---|---|
| Project and app structure, settings, `manage.py` | `config/settings.py`, the four apps, `manage.py` commands used in README |
| Views and URL mapping, URL parameters, HTTP methods, error handling | `*/views.py`, `*/urls.py` (`<int:pk>`, `<str:theme>`), `@require_POST`, `get_object_or_404`, `templates/404.html`, `403.html`, `500.html` |
| Templates, DTL, tags, loops, if/else, inheritance | `templates/base.html` and every page that extends it; `{% regroup %}`, `{% for %}...{% empty %}` in My Skills |
| Debugging and testing | `*/tests.py` (23 tests, run `python manage.py test`) |
| Forms, GET and POST, CSRF, validation, POST redirect | `accounts/forms.py`, `assessments/forms.py` (`clean_file`, `clean`), `{% csrf_token %}`, redirects after POST, GET filters in `catalog/views.py` |
| Models, migrations, ORM, foreign keys | `*/models.py`, `*/migrations/`, queries with `annotate`, `filter`, `F()` in `competencies/services.py` |
| Admin, groups, users, permissions | `*/admin.py`, `seed_demo` (Trainer and Learner groups), `permission_required` in `assessments/views.py` |
| Cookies and sessions | Theme cookie in `accounts/views.py` (`set_theme`); `last_attempt_id` in the session in `assessments/views.py` |
| Authentication, login/logout, protected views | `accounts/urls.py`, `@login_required`, `LOGIN_URL` and session settings in `settings.py` |

## Viva questions to practise

1. Why are roles Django Groups and not a field on the user? How does `permission_required` work?
2. What is the difference between a cookie and a session? Which one do you use for what?
3. What does `{% csrf_token %}` do? What happens if you remove it?
4. Why do you redirect after a successful POST?
5. What is a migration? What happens when you run `makemigrations` and then `migrate`?
6. Why `ForeignKey` with `on_delete=PROTECT` on `Material.competency` but `CASCADE` on `Question.material`?
7. Why is the scoring code in `services.py` and not in the view?
8. Why `F("correct") + n` when updating scores? What does `transaction.atomic()` protect?
9. How do you stop a learner opening `/assessments/upload/`? What status code is returned?
10. What is the course adapter for, and what would you change to use the real iGOT API?

## Demo script (5 minutes)

1. Log in as `learner1`. Show My Skills (empty), take the demo quiz, show the result with explanations.
2. Show My Skills now with a gap, then Recommended courses.
3. Log out, log in as `trainer1`. Upload a PDF, open the material, generate and approve questions (after Phase 2).
4. Try `/assessments/upload/` as a learner to show the 403 page.
5. Show the admin site, then run `python manage.py test`.
6. Say clearly: the course catalogue is sample data and the iGOT connection is simulated.

## Rules of thumb

- Commit to Git at the end of every phase.
- Keep to what the syllabus teaches (function-based views, plain Django forms and templates). Only `llm.py` uses an outside service.
- Never put the API key in the code. It goes in `.env`.
