from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from chama.flags import check_new_loan, check_overdue_loans
from chama.management.commands.seed_staff import create_staff
from chama.models import Contribution, Loan, Repayment, User

PASSWORD = "Member123!"


class Command(BaseCommand):
    help = "Staff accounts + sample members, contributions and loans (also raises flags)."

    def handle(self, *args, **opts):
        create_staff("ChangeMe123!")
        if User.objects.filter(role=User.MEMBER).exists():
            self.stdout.write("Members already exist, nothing added.")
            return
        treasurer = User.objects.get(username="treasurer@chama.com")
        today = timezone.localdate()

        def member(email, name):
            return User.objects.create_user(username=email, email=email, password=PASSWORD, first_name=name, role=User.MEMBER)

        john, aisha, brian, grace = (member("john@chama.com", "John Kamau"), member("aisha@chama.com", "Aisha Hassan"),
                                     member("brian@chama.com", "Brian Mutua"), member("grace@chama.com", "Grace Wanjiru"))

        def contribute(m, amount, months):
            for i in range(months):
                Contribution.objects.create(member=m, amount=Decimal(amount), date=today - timedelta(days=30 * i + 2),
                                            note="Monthly", recorded_by=treasurer)

        contribute(john, 2000, 6); contribute(aisha, 3000, 5); contribute(grace, 2500, 4)
        Contribution.objects.create(member=brian, amount=Decimal(1500), date=today - timedelta(days=60), recorded_by=treasurer)

        old = Loan.objects.create(member=john, amount=Decimal(3000), purpose="Medical", due_date=today - timedelta(days=40),
                                  status=Loan.REPAID, decided_by=treasurer)
        Repayment.objects.create(loan=old, amount=old.total_due, date=today - timedelta(days=45), recorded_by=treasurer)

        late = Loan.objects.create(member=aisha, amount=Decimal(5000), purpose="Stock for shop", due_date=today - timedelta(days=20),
                                   status=Loan.DISBURSED, decided_by=treasurer)
        Repayment.objects.create(loan=late, amount=Decimal(2000), date=today - timedelta(days=25), recorded_by=treasurer)

        Loan.objects.create(member=grace, amount=Decimal(6000), purpose="School fees", due_date=today + timedelta(days=60), status=Loan.PENDING)
        big = Loan.objects.create(member=brian, amount=Decimal(9000), purpose="Business", due_date=today + timedelta(days=90))
        check_new_loan(big)          # above his limit + no recent contribution -> 2 flags
        check_overdue_loans()        # Aisha's loan is overdue -> 1 flag

        self.stdout.write(f"Demo data created. Members sign in with e.g. john@chama.com / {PASSWORD}")
