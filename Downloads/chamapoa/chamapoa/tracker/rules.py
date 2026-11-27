"""The rule-based flagging engine. Every rule is plain if-statements, so a flag can always be explained.
Thresholds come from tbl_rules (loan_multiple, min_contribution, missed_contribution_days)."""
from django.utils import timezone
from .models import FlaggedCase, Loan, Rule, profile_of


def _flag(member, rule_name, severity, loan=None):
    # one open flag per rule per loan, so refreshing a page never creates duplicates
    if not FlaggedCase.objects.filter(member=member, rule_name=rule_name, loan=loan, status="Open").exists():
        FlaggedCase.objects.create(member=member, rule_name=rule_name, severity=severity, loan=loan)


def refresh_compliance(member):
    p = profile_of(member)
    p.is_compliant = not member.flags.filter(status__in=["Open", "Escalated"]).exists()
    p.save()


def check_loan_request(loan):
    """Runs the moment a member submits a loan request."""
    m = loan.member
    if loan.amount > profile_of(m).borrowing_limit:
        _flag(m, "Loan exceeds borrowing limit", "High", loan)
    last = m.contributions.order_by("-date").first()
    gap = Rule.get("missed_contribution_days", 35)
    if last is None or (timezone.localdate() - last.date).days > gap:
        _flag(m, "Loan requested after missed contribution", "Medium", loan)
    refresh_compliance(m)


def check_contribution(contribution):
    """Runs the moment the treasurer records a contribution."""
    if contribution.amount < Rule.get("min_contribution", 1000):
        _flag(contribution.member, "Contribution below the group minimum", "Low")
        refresh_compliance(contribution.member)


def check_overdue():
    """Runs when the treasurer or auditor opens their dashboard."""
    for loan in Loan.objects.filter(status="Approved", due_date__lt=timezone.localdate()):
        if loan.balance > 0:
            _flag(loan.member, "Repayment overdue", "High", loan)
            refresh_compliance(loan.member)
