from django.core.management.base import BaseCommand

from chama.models import User

STAFF = [("treasurer@chama.com", "Peter Otieno", User.TREASURER),
         ("committee@chama.com", "Mary Achieng", User.COMMITTEE)]


def create_staff(password):
    made = []
    for username, name, role in STAFF:
        if not User.objects.filter(username=username).exists():
            User.objects.create_user(username=username, email=username, password=password, first_name=name, role=role)
            made.append((username, role))
    return made


class Command(BaseCommand):
    help = "Create the treasurer and committee accounts (signup can only make members)."

    def add_arguments(self, parser):
        parser.add_argument("--password", default="ChangeMe123!")

    def handle(self, *args, **opts):
        made = create_staff(opts["password"])
        for username, role in made:
            self.stdout.write(f"Created {role}: {username}  password: {opts['password']}")
        if not made:
            self.stdout.write("Staff accounts already exist.")
