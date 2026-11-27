from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from tracker.models import Contribution, MemberProfile, Rule, User


class Command(BaseCommand):
    help = "Creates the group rules and demo users (safe to run twice)."

    def handle(self, *a, **k):
        for name, val, desc in [("loan_multiple", 3, "Borrowing limit = total savings x this number"),
                                ("min_contribution", 1000, "Smallest allowed monthly contribution (KES)"),
                                ("missed_contribution_days", 35, "Days without a contribution counted as missed")]:
            Rule.objects.get_or_create(name=name, defaults={"value": val, "description": desc})
        people = [("Tabitha Treasurer", "treasurer@chamapoa.co.ke", "treasurer"), ("Aaron Auditor", "auditor@chamapoa.co.ke", "auditor"),
          ("Wanjiku Kamau", "wanjiku@chamapoa.co.ke", "member"), ("Otieno Odhiambo", "otieno@chamapoa.co.ke", "member"),
          ("Achieng Ouma", "achieng@chamapoa.co.ke", "member")]

        users = {}
        for name, email, role in people:
            u, new = User.objects.get_or_create(email=email, defaults={"username": email, "first_name": name, "role": role})
            if new:
                u.set_password("Chama@2026"); u.save()
            if role == "member":
                MemberProfile.objects.get_or_create(user=u)
            users[email] = u

        today, tre = timezone.localdate(), users["treasurer@chamapoa.co.ke"]
        if not Contribution.objects.exists():
            for months in (2, 1, 0):
                Contribution.objects.create(member=users["wanjiku@chamapoa.co.ke"], amount=5000, recorded_by=tre,
                                            date=today - timedelta(days=30 * months))
            Contribution.objects.create(member=users["otieno@chamapoa.co.ke"], amount=3000, recorded_by=tre,
                                        date=today - timedelta(days=70))
            for m in User.objects.filter(role="member"):
                m.profile.recalc()
        self.stdout.write(self.style.SUCCESS("Demo data ready. Password for every demo user: Chama@2026"))
