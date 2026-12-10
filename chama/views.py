from decimal import Decimal

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.db.models.functions import TruncMonth
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .decorators import ROLE_HOME, role_required
from .flags import borrowing_limit, check_new_loan, check_overdue_loans, overdue_loans, total_contributions
from .forms import ContributionForm, LoanForm, RepaymentForm, ReviewForm, SignupForm, normalize_contact
from .models import AuditLog, Contribution, FlaggedCase, Loan, Repayment, User, audit

ZERO = Decimal("0")


def flash_errors(request, form):
    for field, errors in form.errors.items():
        label = form.fields[field].label if field in form.fields else ""
        for e in errors:
            messages.error(request, f"{label}: {e}" if label else e)


# ------------------------------------------------------------------ auth
def home(request):
    if request.user.is_authenticated:
        return redirect(ROLE_HOME[request.user.role])
    return redirect("login")


def login_view(request):
    if request.user.is_authenticated:
        return redirect("home")
    if request.method == "POST":
        contact = normalize_contact(request.POST.get("contact", ""))
        user = authenticate(request, username=contact, password=request.POST.get("password", ""))
        if user is not None:
            login(request, user)
            audit(user, "LOGIN")
            return redirect("home")
        messages.error(request, "Invalid credentials. Check your email/phone number and password.")
    return render(request, "chama/login.html", {"posted": request.POST})


def signup_view(request):
    if request.user.is_authenticated:
        return redirect("home")
    if request.method == "POST":
        form = SignupForm(request.POST)
        if form.is_valid():
            user = form.save()
            audit(user, "SIGNUP", user.username)
            messages.success(request, "Account created! Please sign in.")
            return redirect("login")
        flash_errors(request, form)
    return render(request, "chama/signup.html", {"posted": request.POST})


@require_POST
def logout_view(request):
    logout(request)
    return redirect("login")


def idle_logout(request):
    """The browser jumps here after the user has been idle too long."""
    logout(request)
    messages.info(request, "You were signed out because you were inactive. Please sign in again.")
    return redirect("login")


@login_required
def ping(request):
    """Called quietly while the user is active; it keeps the server session alive."""
    return HttpResponse(status=204)


# ------------------------------------------------------------------ shared helpers
def pool_stats():
    contributions = Contribution.objects.aggregate(t=Sum("amount"))["t"] or ZERO
    repaid = Repayment.objects.aggregate(t=Sum("amount"))["t"] or ZERO
    disbursed = Loan.objects.filter(status__in=[Loan.DISBURSED, Loan.REPAID]).aggregate(t=Sum("amount"))["t"] or ZERO
    return {
        "contributions": contributions, "repaid": repaid, "disbursed": disbursed,
        "pool": contributions + repaid - disbursed,
        "active_loans": Loan.objects.filter(status=Loan.DISBURSED).count(),
        "overdue": len(overdue_loans()),
        "open_flags": FlaggedCase.objects.filter(status=FlaggedCase.OPEN).count(),
        "pending": Loan.objects.filter(status=Loan.PENDING).count(),
    }


def member_rows():
    rows = []
    for m in User.objects.filter(role=User.MEMBER).order_by("first_name", "username"):
        balance = sum((l.balance for l in m.loans.filter(status=Loan.DISBURSED)), ZERO)
        rows.append({"member": m, "contributed": total_contributions(m),
                     "limit": borrowing_limit(m), "balance": balance})
    return rows


def sorted_flags():
    order = {FlaggedCase.OPEN: 0, FlaggedCase.ESCALATED: 1, FlaggedCase.CLEARED: 2}
    flags = list(FlaggedCase.objects.select_related("member", "loan", "reviewed_by"))
    flags.sort(key=lambda f: (order.get(f.status, 3), -f.created_at.timestamp()))
    return flags


# ------------------------------------------------------------------ member
@role_required("member")
def member_dashboard(request):
    user = request.user
    loans = list(user.loans.all())
    active = [l for l in loans if l.status == Loan.DISBURSED and l.balance > 0]
    return render(request, "chama/member.html", {
        "contributions": user.contributions.select_related("recorded_by"),
        "loans": loans,
        "total": total_contributions(user),
        "limit": borrowing_limit(user),
        "active_balance": sum((l.balance for l in active), ZERO),
        "next_due": min((l.due_date for l in active), default=None),
    })


@role_required("member")
@require_POST
def member_apply(request):
    form = LoanForm(request.POST)
    if not form.is_valid():
        flash_errors(request, form)
    elif Loan.objects.filter(member=request.user, status__in=[Loan.PENDING, Loan.APPROVED, Loan.DISBURSED]).exists():
        messages.error(request, "You already have an open loan or application.")
    else:
        d = form.cleaned_data
        loan = Loan.objects.create(member=request.user, amount=d["amount"], purpose=d["purpose"], due_date=d["due_date"])
        raised = check_new_loan(loan)
        audit(request.user, "LOAN_APPLICATION", f"loan #{loan.pk} amount {loan.amount}")
        if any(f.rule == FlaggedCase.RULE_LIMIT for f in raised):
            messages.warning(request, "Application sent. It is above your borrowing limit, so it was flagged for committee review.")
        else:
            messages.success(request, "Loan application sent.")
    return redirect("member_dashboard")


# ------------------------------------------------------------------ treasurer
@role_required("treasurer")
def treasurer_dashboard(request):
    check_overdue_loans()
    stats = pool_stats()
    return render(request, "chama/treasurer.html", {
        "stats": stats,
        "members": User.objects.filter(role=User.MEMBER).order_by("first_name", "username"),
        "contributions": Contribution.objects.select_related("member", "recorded_by")[:25],
        "loans": Loan.objects.select_related("member"),
        "flags": sorted_flags(),
        "rows": member_rows(),
        "today": timezone.localdate().isoformat(),
    })


@role_required("treasurer")
@require_POST
def add_contribution(request):
    form = ContributionForm(request.POST)
    if form.is_valid():
        d = form.cleaned_data
        c = Contribution.objects.create(member=d["member"], amount=d["amount"], date=d["date"],
                                        note=d["note"], recorded_by=request.user)
        audit(request.user, "CONTRIBUTION", f"{d['member'].display_name} KES {c.amount}")
        messages.success(request, "Contribution recorded.")
    else:
        flash_errors(request, form)
    return redirect("treasurer_dashboard")


@role_required("treasurer")
@require_POST
def loan_action(request, pk, action):
    loan = get_object_or_404(Loan, pk=pk)
    if action in ("approve", "reject") and loan.status == Loan.PENDING:
        loan.status = Loan.APPROVED if action == "approve" else Loan.REJECTED
        loan.decided_by, loan.decided_at = request.user, timezone.now()
        loan.save()
        audit(request.user, "LOAN_" + loan.status.upper(), f"loan #{loan.pk}")
        messages.success(request, f"Loan {loan.get_status_display().lower()}.")
    elif action == "disburse" and loan.status == Loan.APPROVED:
        loan.status = Loan.DISBURSED
        loan.save()
        audit(request.user, "LOAN_DISBURSED", f"loan #{loan.pk} amount {loan.amount}")
        messages.success(request, "Loan marked as disbursed.")
    else:
        messages.error(request, "That action is not allowed for this loan.")
    return redirect("treasurer_dashboard")


@role_required("treasurer")
@require_POST
def loan_repay(request, pk):
    loan = get_object_or_404(Loan, pk=pk)
    form = RepaymentForm(request.POST)
    if loan.status != Loan.DISBURSED:
        messages.error(request, "That loan is not active.")
    elif not form.is_valid():
        flash_errors(request, form)
    elif form.cleaned_data["amount"] > loan.balance:
        messages.error(request, f"That is more than the balance (KES {loan.balance:,.2f}).")
    else:
        Repayment.objects.create(loan=loan, amount=form.cleaned_data["amount"], recorded_by=request.user)
        if loan.balance <= 0:
            loan.status = Loan.REPAID
            loan.save()
        audit(request.user, "REPAYMENT", f"loan #{loan.pk} KES {form.cleaned_data['amount']}")
        messages.success(request, "Repayment recorded.")
    return redirect("treasurer_dashboard")


# ------------------------------------------------------------------ flag review (treasurer AND committee)
@role_required("treasurer", "committee")
@require_POST
def review_flag(request, pk):
    case = get_object_or_404(FlaggedCase, pk=pk)
    form = ReviewForm(request.POST)
    if case.status == FlaggedCase.CLEARED:
        messages.error(request, "That case is already cleared.")
    elif form.is_valid():
        case.status = form.cleaned_data["status"]
        case.notes = form.cleaned_data["notes"].strip()
        case.reviewed_by, case.reviewed_at = request.user, timezone.now()
        case.save()
        audit(request.user, "FLAG_" + case.status.upper(), f"case #{case.pk}: {case.notes[:120]}")
        messages.success(request, f"Case marked {case.status.lower()}.")
    else:
        flash_errors(request, form)
    return redirect(ROLE_HOME[request.user.role])


# ------------------------------------------------------------------ committee / auditor
@role_required("committee")
def committee_dashboard(request):
    check_overdue_loans()
    flags = sorted_flags()
    monthly = (Contribution.objects.annotate(m=TruncMonth("date")).values("m")
               .annotate(total=Sum("amount")).order_by("m"))
    chart = {
        "months": [r["m"].strftime("%b %Y") for r in monthly],
        "totals": [float(r["total"]) for r in monthly],
        "flag_labels": ["Open", "Escalated", "Cleared"],
        "flag_counts": [sum(1 for f in flags if f.status == s) for s in ("Open", "Escalated", "Cleared")],
    }
    return render(request, "chama/committee.html", {
        "stats": pool_stats(), "flags": flags, "chart_data": chart,
        "loans": Loan.objects.select_related("member"),
        "rows": member_rows(),
        "log": AuditLog.objects.select_related("user")[:50],
    })
