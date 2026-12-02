"""Fill the database with everything needed for a demo.

    python manage.py seed_demo

Safe to run more than once. Creates: the Learner and Trainer groups (with permissions),
the 12 sample competencies, a sample course catalogue, two demo users and one demo quiz.
All course titles are SAMPLE entries. Replace them with real titles from the public catalogue.
"""
from django.contrib.auth.models import Group, Permission, User
from django.core.management.base import BaseCommand

from accounts.models import Profile
from accounts.roles import LEARNER, TRAINER
from assessments.models import Material, Question
from catalog.models import Course
from competencies.models import Competency

S, T, D, B = (Competency.Domain.STATISTICAL, Competency.Domain.TECHNICAL,
              Competency.Domain.DIGITAL, Competency.Domain.BEHAVIOURAL)

COMPETENCIES = [
    ("Survey Design", S, "Planning questionnaires and surveys."),
    ("Sampling Methods", S, "Choosing and using sampling techniques."),
    ("National Accounts", S, "Basics of GDP and national accounts."),
    ("Data Quality and Metadata", S, "Quality checks and metadata standards."),
    ("Python", T, "Python for data work."),
    ("SQL", T, "Querying databases."),
    ("Data Visualization", T, "Charts and dashboards."),
    ("AI / ML Basics", T, "Basic ideas of AI and machine learning."),
    ("Cybersecurity", D, "Safe use of systems and data."),
    ("Data Privacy", D, "Protecting personal and survey data."),
    ("Communication", B, "Clear reports and presentations."),
    ("Ethics and Integrity", B, "Ethical use of official data."),
]

BEG, INT = Course.Level.BEGINNER, Course.Level.INTERMEDIATE
IGOT, NSSTA = Course.Source.IGOT, Course.Source.NSSTA

# (competency, title, level, source, hours)   -- SAMPLE entries only
COURSES = [
    ("Survey Design", "Designing Questionnaires for Household Surveys", BEG, IGOT, 3),
    ("Survey Design", "Survey Planning and Field Operations", INT, NSSTA, 6),
    ("Sampling Methods", "Basics of Sampling Methods", BEG, IGOT, 3),
    ("Sampling Methods", "Stratified and Cluster Sampling in Practice", INT, NSSTA, 6),
    ("National Accounts", "Introduction to National Accounts and GDP", BEG, IGOT, 4),
    ("National Accounts", "Compiling Production and Expenditure Estimates", INT, NSSTA, 8),
    ("Data Quality and Metadata", "Metadata Standards Essentials", BEG, IGOT, 2),
    ("Data Quality and Metadata", "Data Quality Frameworks for Official Statistics", INT, NSSTA, 5),
    ("Python", "Python for Data Analysis: Getting Started", BEG, IGOT, 6),
    ("Python", "Data Wrangling with pandas", INT, IGOT, 8),
    ("SQL", "SQL Basics for Government Data", BEG, IGOT, 4),
    ("SQL", "Intermediate SQL: Joins and Aggregation", INT, IGOT, 5),
    ("Data Visualization", "Visualising Statistics: Charts that Communicate", BEG, IGOT, 3),
    ("Data Visualization", "Building Dashboards for Decision Makers", INT, NSSTA, 6),
    ("AI / ML Basics", "AI and Machine Learning Fundamentals", BEG, IGOT, 5),
    ("AI / ML Basics", "Machine Learning for Official Statistics", INT, NSSTA, 8),
    ("Cybersecurity", "Cyber Security Awareness for Officials", BEG, IGOT, 2),
    ("Cybersecurity", "Securing Government Data Systems", INT, IGOT, 5),
    ("Data Privacy", "Data Protection and Privacy Basics", BEG, IGOT, 2),
    ("Data Privacy", "Handling Confidential Survey Data", INT, NSSTA, 4),
    ("Communication", "Writing Clear Statistical Reports", BEG, IGOT, 3),
    ("Communication", "Presenting Data to Policy Makers", INT, NSSTA, 4),
    ("Ethics and Integrity", "Ethics in Public Service", BEG, IGOT, 2),
    ("Ethics and Integrity", "Professional Ethics in Official Statistics", INT, NSSTA, 3),
]

DEMO_TEXT = (
    "A population is the whole group we want to know about. A sample is a smaller part of it that we "
    "actually study. A sampling frame is the list or source from which units can be selected. In simple "
    "random sampling every unit has an equal chance of selection. In stratified sampling the population is "
    "first divided into similar groups called strata, and a sample is drawn from each stratum."
)

# (competency, text, A, B, C, D, correct, explanation, difficulty)
DEMO_QUESTIONS = [
    ("Sampling Methods", "In simple random sampling, which statement is true?",
     "Every unit has an equal chance of being selected.", "Only units from one area are selected.",
     "Units are chosen by the interviewer's convenience.", "Selection depends on the respondent's income.",
     "A", "Simple random sampling gives every unit the same chance of selection.", "easy"),
    ("Sampling Methods", "Dividing the population into similar groups and drawing a sample from every group is called:",
     "Cluster sampling", "Stratified sampling", "Quota sampling", "Snowball sampling",
     "B", "The similar groups are called strata, so this method is stratified sampling.", "medium"),
    ("Sampling Methods", "A sampling frame is:",
     "A list or source from which units of the population can be selected.", "The final report of a survey.",
     "The questionnaire.", "The method of computing averages.",
     "A", "The frame is what you select your sample from. A poor frame leads to poor coverage.", "easy"),
    ("Survey Design", "Which question is a leading question that should be avoided in a survey?",
     "How many members live in your household?", "Do you agree that the new scheme has greatly improved your life?",
     "What is your age in completed years?", "In which month did you last work?",
     "B", "It pushes the respondent towards agreeing. Good survey questions are neutral.", "medium"),
    ("Data Quality and Metadata", "Metadata is best described as:",
     "Data that describes other data, such as definitions, units and source.", "Data that was collected twice.",
     "Data that contains errors.", "A type of chart.",
     "A", "Metadata tells users what the data means, how it was collected and how to use it.", "easy"),
]


class Command(BaseCommand):
    help = "Create demo groups, competencies, sample courses, demo users and one demo quiz."

    def handle(self, *args, **options):
        # groups and permissions (Unit V)
        trainer_group, _ = Group.objects.get_or_create(name=TRAINER)
        learner_group, _ = Group.objects.get_or_create(name=LEARNER)
        trainer_group.permissions.set(
            Permission.objects.filter(content_type__app_label="assessments",
                                      content_type__model__in=["material", "question"])
        )
        learner_group.permissions.set(
            Permission.objects.filter(codename__in=["view_course", "view_competency"])
        )

        comps = {}
        for name, domain, description in COMPETENCIES:
            comps[name], _ = Competency.objects.get_or_create(
                name=name, defaults={"domain": domain, "description": description})

        for comp_name, title, level, source, hours in COURSES:
            Course.objects.get_or_create(
                title=title, competency=comps[comp_name],
                defaults={"level": level, "source": source, "duration_hours": hours,
                          "description": "Sample course entry. Replace with a real course from the public catalogue."})

        trainer = self._user("trainer1", trainer_group, "Senior Statistical Officer", "Training Division")
        self._user("learner1", learner_group, "Statistical Investigator", "Field Operations")

        material, created = Material.objects.get_or_create(
            title="Introduction to Sampling (demo)", uploaded_by=trainer,
            defaults={"competency": comps["Sampling Methods"], "text": DEMO_TEXT})
        if created:
            for comp_name, text, a, b, c, d, correct, why, level in DEMO_QUESTIONS:
                Question.objects.create(
                    material=material, competency=comps[comp_name], text=text,
                    option_a=a, option_b=b, option_c=c, option_d=d, correct=correct,
                    explanation=why, difficulty=level, status=Question.Status.APPROVED)

        if options["verbosity"] > 0:
            self.stdout.write(self.style.SUCCESS("Demo data ready."))
            self.stdout.write("Log in with  trainer1 / demo12345  or  learner1 / demo12345  (demo only, change before sharing).")

    def _user(self, username, group, designation, department):
        user, created = User.objects.get_or_create(username=username, defaults={"email": f"{username}@example.com"})
        if created:
            user.set_password("demo12345")
            user.save()
            Profile.objects.create(user=user, designation=designation, department=department)
        user.groups.add(group)
        return user
