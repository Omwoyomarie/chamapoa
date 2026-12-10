from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Sum
from django.utils import timezone

MONEY_MIN = MinValueValidator(Decimal("0.01"))


class User(AbstractUser):
    """username holds the member's email or phone number; first_name holds the full name."""
    MEMBER, TREASURER, COMMITTEE = "member", "treasurer", "committee"
    ROLE_CHOICES = [(MEMBER, "Member"), (TREASURER, "Treasurer"), (COMMITTEE, "Committee / Auditor")]
    role = models.CharField(max_length=12, choices=ROLE_CHOICES, default=MEMBER)

    class Meta:
        db_table = "tbl_users"

    @property
    def display_name(self):
        return self.first_name or self.username


class Contribution(models.Model):
    member = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="contributions")
    amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MONEY_MIN])
    date = models.DateField(default=timezone.localdate)
    note = models.CharField(max_length=200, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="recorded_contributions")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "tbl_contributions"
        ordering = ["-date", "-id"]


class Loan(models.Model):
    PENDING, APPROVED, REJECTED, DISBURSED, REPAID = "pending", "approved", "rejected", "disbursed", "repaid"
    STATUS_CHOICES = [(PENDING, "Pending"), (APPROVED, "Approved"), (REJECTED, "Declined"),
                      (DISBURSED, "Disbursed"), (REPAID, "Repaid")]

    member = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="loans")
    amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MONEY_MIN])
    purpose = models.CharField(max_length=200)
    due_date = models.DateField()
    interest_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("10.00"))
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PENDING)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="decided_loans")
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "tbl_loans"
        ordering = ["-created_at"]

    @property
    def total_due(self):
        return (self.amount * (1 + self.interest_rate / 100)).quantize(Decimal("0.01"))

    @property
    def paid(self):
        return self.repayments.aggregate(t=Sum("amount"))["t"] or Decimal("0")

    @property
    def balance(self):
        return max(self.total_due - self.paid, Decimal("0"))

    @property
    def is_overdue(self):
        return self.status == self.DISBURSED and self.due_date < timezone.localdate() and self.balance > 0


class Repayment(models.Model):
    loan = models.ForeignKey(Loan, on_delete=models.PROTECT, related_name="repayments")
    amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MONEY_MIN])
    date = models.DateField(default=timezone.localdate)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="recorded_repayments")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "tbl_repayments"
        ordering = ["-date", "-id"]


class FlaggedCase(models.Model):
    RULE_LIMIT = "Loan above limit"
    RULE_MISSED = "Missed contributions"
    RULE_OVERDUE = "Overdue repayment"
    OPEN, CLEARED, ESCALATED = "Open", "Cleared", "Escalated"

    member = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="flags")
    loan = models.ForeignKey(Loan, on_delete=models.CASCADE, related_name="flags")
    rule = models.CharField(max_length=60)
    severity = models.CharField(max_length=10)          # High / Medium / Low
    status = models.CharField(max_length=10, default=OPEN)
    details = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)                # the reviewer's decision
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_flags")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "tbl_flagged_cases"
        unique_together = [("loan", "rule")]            # the engine never makes duplicates


class RuleSetting(models.Model):
    """Rule thresholds live in the database so they can change without touching code."""
    key = models.CharField(max_length=60, unique=True)
    value = models.DecimalField(max_digits=10, decimal_places=2)
    description = models.CharField(max_length=200, blank=True)

    class Meta:
        db_table = "tbl_rules"

    def __str__(self):
        return f"{self.key} = {self.value}"


DEFAULT_RULES = {
    "loan_multiplier": (Decimal("3"), "Borrowing limit = this x the member's total contributions"),
    "missed_contribution_days": (Decimal("35"), "Flag a loan request if no contribution in this many days"),
    "overdue_grace_days": (Decimal("7"), "Flag a loan this many days after its due date if still unpaid"),
}


def get_rule(key):
    value, desc = DEFAULT_RULES[key]
    obj, _ = RuleSetting.objects.get_or_create(key=key, defaults={"value": value, "description": desc})
    return obj.value


class AuditLog(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    action = models.CharField(max_length=40)
    details = models.CharField(max_length=250, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "tbl_audit_log"
        ordering = ["-id"]


def audit(user, action, details=""):
    AuditLog.objects.create(user=user, action=action, details=str(details)[:250])
