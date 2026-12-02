"""Roles are Django Groups (Unit V: groups, users and permissions)."""

LEARNER = "Learner"
TRAINER = "Trainer"


def is_trainer(user):
    return user.is_authenticated and user.groups.filter(name=TRAINER).exists()
