"""Database tables. Django creates them in MySQL with the names from Chapter 4.5.6 (tbl_...)."""
from decimal import Decimal
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Sum


class User(AbstractUser):                       # tbl_users: login details + role
    ROLES = [("member", "Member"), ("treasurer", "Treasurer"), ("auditor", "Committee / Auditor")]
    email = models.EmailField(unique=True)
    role = models.CharField(max_length=10, choices=ROLES, default="member")
    REQUIRED_FIELDS = ["email"]

    class Meta:
        db_table = "tbl_users"

    def __str__(self):
        return self.get_full_name() or self.email


class Rule(models.Model):                       # tbl_rules: thresholds the flagging engine uses
    name = models.CharField(max_length=40, unique=True)
    value = models.DecimalField(max_digits=12, decimal_places=2)
    description = models.CharField(max_length=200, blank=True)

    class Meta:
        db_table = "tbl_rules"

    @classmethod
    def get(cls, name, default):
        r = cls.objects.filter(name=name).first()
        return r.value if r else Decimal(default)

    def __str__(self):
        return f"{self.name} = {self.value}"


class MemberProfile(models.Model):              # tbl_member_profiles: totals and compliance
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    total_contributed = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    is_compliant = models.BooleanField(default=True)

    class Meta:
        db_table = "tbl_member_profiles"

    @property
    def borrowing_limit(self):                  # limit = total savings x loan multiple (from tbl_rules)
        return self.total_contributed * Rule.get("loan_multiple", 3)

    def recalc(self):
        self.total_contributed = self.user.contributions.aggregate(s=Sum("amount"))["s"] or Decimal(0)
        self.save()


def profile_of(user):
    return MemberProfile.objects.get_or_create(user=user)[0]


class Contribution(models.Model):               # tbl_contributions
    member = models.ForeignKey(User, on_delete=models.CASCADE, related_name="contributions")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    date = models.DateField()
    recorded_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)     # audit trail

    class Meta:
        db_table = "tbl_contributions"
        ordering = ["-date", "-id"]


class Loan(models.Model):                       # tbl_loans
    STATUS = [("Pending", "Pending"), ("Approved", "Approved"), ("Declined", "Declined"), ("Repaid", "Repaid")]
    member = models.ForeignKey(User, on_delete=models.CASCADE, related_name="loans")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    purpose = models.CharField(max_length=200)
    due_date = models.DateField()
    status = models.CharField(max_length=10, choices=STATUS, default="Pending")
    decided_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "tbl_loans"
        ordering = ["-created_at"]

    @property
    def paid(self):
        return self.repayments.aggregate(s=Sum("amount"))["s"] or Decimal(0)

    @property
    def balance(self):
        return self.amount - self.paid


class Repayment(models.Model):                  # tbl_repayments: every instalment is kept
    loan = models.ForeignKey(Loan, on_delete=models.CASCADE, related_name="repayments")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    date = models.DateField()
    recorded_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "tbl_repayments"


class FlaggedCase(models.Model):                # tbl_flagged_cases
    STATUS = [("Open", "Open"), ("Cleared", "Cleared"), ("Escalated", "Escalated")]
    member = models.ForeignKey(User, on_delete=models.CASCADE, related_name="flags")
    loan = models.ForeignKey(Loan, null=True, blank=True, on_delete=models.CASCADE)
    rule_name = models.CharField(max_length=80)
    severity = models.CharField(max_length=10)
    status = models.CharField(max_length=10, choices=STATUS, default="Open")
    notes = models.CharField(max_length=300, blank=True)
    reviewed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "tbl_flagged_cases"
        ordering = ["-created_at"]
