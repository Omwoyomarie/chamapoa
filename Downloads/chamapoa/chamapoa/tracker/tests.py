"""Run with: python manage.py test   (functional tests + rule-accuracy tests, as in Chapter 3.2.4)"""
from datetime import timedelta
from decimal import Decimal
from django.test import TestCase
from django.utils import timezone
from .models import Contribution, FlaggedCase, Loan, MemberProfile, Rule, User, profile_of

PW = "Chama@2026"


def make(phone, role, name="Test"):
    u = User.objects.create_user(username=phone, phone=phone, password=PW, role=role, first_name=name)
    if role == "member":
        MemberProfile.objects.create(user=u)
    return u


class ChamapoaTests(TestCase):
    def setUp(self):
        self.tre, self.aud, self.m = make("0700000001", "treasurer"), make("0700000002", "auditor"), make("0711000001", "member", "Wanjiku")

    def save(self, amount, days_ago=0):
        Contribution.objects.create(member=self.m, amount=amount, recorded_by=self.tre, date=timezone.localdate() - timedelta(days=days_ago))
        profile_of(self.m).recalc()

    def loan(self, amount):
        self.client.login(username=self.m.phone, password=PW)
        self.client.post("/member/", {"amount": amount, "purpose": "School fees", "due_date": "2027-03-01"})

    def test_signup_then_login(self):
        self.client.post("/", {"action": "signup", "name": "Achieng", "phone": "0722 000 111", "password": PW, "password2": PW})
        self.assertTrue(User.objects.filter(phone="0722000111", role="member").exists())
        r = self.client.post("/", {"action": "login", "phone": "0722000111", "password": PW})
        self.assertRedirects(r, "/home/", fetch_redirect_response=False)

    def test_signup_rejects_mismatched_passwords(self):
        self.client.post("/", {"action": "signup", "name": "A", "phone": "0722000111", "password": PW, "password2": "other"})
        self.assertFalse(User.objects.filter(phone="0722000111").exists())

    def test_each_role_lands_on_its_own_page(self):
        for u, page in ((self.m, "/member/"), (self.tre, "/treasurer/"), (self.aud, "/auditor/")):
            self.client.login(username=u.phone, password=PW)
            self.assertRedirects(self.client.get("/home/"), page, fetch_redirect_response=False)
            self.assertEqual(self.client.get(page).status_code, 200)

    def test_member_cannot_open_staff_pages(self):
        self.client.login(username=self.m.phone, password=PW)
        for page in ("/treasurer/", "/auditor/", "/members/"):
            self.assertEqual(self.client.get(page).status_code, 403)

    def test_anonymous_is_sent_to_login(self):
        self.assertEqual(self.client.get("/member/").status_code, 302)

    def test_loan_above_limit_is_flagged(self):
        self.save(5000)                                   # limit = 3 x 5000 = 15000
        self.loan(90000)
        self.assertTrue(FlaggedCase.objects.filter(rule_name="Loan exceeds borrowing limit", severity="High").exists())

    def test_loan_within_limit_is_not_flagged(self):
        self.save(5000)
        self.loan(10000)
        self.assertEqual(FlaggedCase.objects.count(), 0)

    def test_missed_contribution_then_loan_is_flagged(self):
        self.save(5000, days_ago=60)
        self.loan(1000)
        self.assertTrue(FlaggedCase.objects.filter(rule_name="Loan requested after missed contribution").exists())
        self.assertFalse(FlaggedCase.objects.filter(rule_name="Loan exceeds borrowing limit").exists())

    def test_threshold_comes_from_rule_table(self):
        Rule.objects.create(name="loan_multiple", value=1)
        self.save(5000)
        self.loan(10000)                                  # fine at 3x, too high at 1x
        self.assertTrue(FlaggedCase.objects.filter(rule_name="Loan exceeds borrowing limit").exists())

    def test_small_contribution_is_flagged(self):
        self.client.login(username=self.tre.phone, password=PW)
        self.client.post("/treasurer/", {"action": "contribution", "member": self.m.id, "amount": 200, "date": "2026-11-01"})
        self.assertTrue(FlaggedCase.objects.filter(rule_name="Contribution below the group minimum").exists())
        self.assertEqual(Contribution.objects.get().recorded_by, self.tre)

    def test_approve_then_repay_closes_loan(self):
        self.save(5000)
        self.loan(10000)
        loan = Loan.objects.get()
        self.client.login(username=self.tre.phone, password=PW)
        self.client.post("/treasurer/", {"action": "decide", "loan_id": loan.id, "decision": "approve"})
        self.client.post("/treasurer/", {"action": "repayment", "loan_id": loan.id, "amount": 4000})
        self.client.post("/treasurer/", {"action": "repayment", "loan_id": loan.id, "amount": 6000})
        loan.refresh_from_db()
        self.assertEqual(loan.status, "Repaid")
        self.assertEqual(loan.repayments.count(), 2)

    def test_cannot_repay_more_than_balance(self):
        self.save(5000)
        self.loan(10000)
        loan = Loan.objects.get()
        self.client.login(username=self.tre.phone, password=PW)
        self.client.post("/treasurer/", {"action": "decide", "loan_id": loan.id, "decision": "approve"})
        self.client.post("/treasurer/", {"action": "repayment", "loan_id": loan.id, "amount": 99999})
        self.assertEqual(loan.repayments.count(), 0)

    def test_overdue_loan_is_flagged(self):
        Loan.objects.create(member=self.m, amount=5000, purpose="x", status="Approved", due_date=timezone.localdate() - timedelta(days=3))
        self.client.login(username=self.aud.phone, password=PW)
        self.client.get("/auditor/")
        self.client.get("/auditor/")                      # twice: still only one flag
        self.assertEqual(FlaggedCase.objects.filter(rule_name="Repayment overdue").count(), 1)

    def test_auditor_updates_flag_with_notes(self):
        f = FlaggedCase.objects.create(member=self.m, rule_name="x", severity="High")
        self.client.login(username=self.aud.phone, password=PW)
        self.client.post("/auditor/", {"action": "update_flag", "flag_id": f.id, "status": "Escalated", "notes": "Call the member"})
        f.refresh_from_db()
        self.assertEqual((f.status, f.notes, f.reviewed_by), ("Escalated", "Call the member", self.aud))
