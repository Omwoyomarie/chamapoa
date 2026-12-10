"""The rule-based flagging engine. Deterministic: the same data always gives the same flags."""
from datetime import timedelta
from decimal import Decimal

from django.db.models import Sum
from django.utils import timezone

from .models import FlaggedCase, Loan, get_rule


def total_contributions(member):
    return member.contributions.aggregate(t=Sum("amount"))["t"] or Decimal("0")


def borrowing_limit(member):
    return (total_contributions(member) * get_rule("loan_multiplier")).quantize(Decimal("0.01"))


def _flag(loan, rule, severity, details):
    # get_or_create on (loan, rule): never duplicates, and a Cleared flag is not re-opened
    return FlaggedCase.objects.get_or_create(
        loan=loan, rule=rule,
        defaults={"member": loan.member, "severity": severity, "details": details},
    )[0]


def check_new_loan(loan):
    """Run right after a loan application is saved. Returns the list of flags raised."""
    raised = []
    limit = borrowing_limit(loan.member)
    if loan.amount > limit:
        raised.append(_flag(loan, FlaggedCase.RULE_LIMIT, "High",
                            f"Requested KES {loan.amount:,.2f}; borrowing limit is KES {limit:,.2f}."))
    days = int(get_rule("missed_contribution_days"))
    last = loan.member.contributions.order_by("-date").first()
    if last is None or last.date < timezone.localdate() - timedelta(days=days):
        raised.append(_flag(loan, FlaggedCase.RULE_MISSED, "Medium",
                            f"No contribution in the {days} days before this loan request."))
    return raised


def overdue_loans():
    today = timezone.localdate()
    qs = Loan.objects.filter(status=Loan.DISBURSED, due_date__lt=today).select_related("member")
    return [loan for loan in qs if loan.balance > 0]


def check_overdue_loans():
    """Runs whenever the treasurer or committee dashboard opens (and after repayments)."""
    grace = int(get_rule("overdue_grace_days"))
    cutoff = timezone.localdate() - timedelta(days=grace)
    for loan in overdue_loans():
        if loan.due_date < cutoff:
            _flag(loan, FlaggedCase.RULE_OVERDUE, "High",
                  f"Due {loan.due_date:%d %b %Y}; KES {loan.balance:,.2f} still unpaid.")
