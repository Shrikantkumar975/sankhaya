
LEARNER = "Learner"
TRAINER = "Trainer"


def is_trainer(user):
    return user.is_authenticated and user.groups.filter(name=TRAINER).exists()
