# Sankhaya

An AI-assisted learning platform for officials in India's Official Statistical System (Django course project, INT253).
Trainers upload learning material and prepare quizzes. Learners take quizzes, see their skill gaps, and get course suggestions.

> Course and competency data is **sample data**. There is no connection to the real iGOT Karmayogi system.
> Course recommendations use MongoDB's `courses` collection only; the course browsing page still uses the Django sample catalogue.

## Run it

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
npm ci
npm run build:css
cp .env.example .env            # Windows: copy .env.example .env
python manage.py migrate
python manage.py seed_demo      # groups, 12 competencies, sample courses, demo users, one demo quiz
python manage.py runserver
```

Open http://127.0.0.1:8000 and log in as `learner1` or `trainer1` (password `demo12345`, demo only).
Create an admin with `python manage.py createsuperuser`, then open `/admin/`.
Run the tests with `python manage.py test`.

Tailwind CSS is compiled into `static/css/tailwind.css` with `npm run build:css`. Google Fonts are loaded from a CDN.

## Project layout

| App | Job |
|---|---|
| `accounts` | Registration, login/logout, roles (Django Groups), profile, theme cookie |
| `competencies` | Competency list, learner scores, skill-gap logic (`services.py`), My Skills page |
| `catalog` | Sample course catalogue, adapter, recommendation logic |
| `assessments` | Material upload, questions, quiz taking, scoring, results |
| `templates/`, `static/` | Shared layout, error pages, CSS |

The step-by-step plan is in `docs/EXECUTION_PLAN.md`.
