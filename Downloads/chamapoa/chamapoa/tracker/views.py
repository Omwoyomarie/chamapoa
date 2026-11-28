from datetime import date
from decimal import Decimal, InvalidOperation
from functools import wraps

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.db.models.functions import TruncMonth
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from . import rules
from .models import Contribution, FlaggedCase, Loan, MemberProfile, Repayment, User, profile_of


# ---------- small helpers ----------
def clean_email(e):
    return (e or "").strip().lower()



def money(v):
    try:
        d = Decimal(v)
    except (InvalidOperation, TypeError):
        return None
    return d if d > 0 else None


def role_required(*roles):
    """Role-based access control: only the listed roles may open the page."""
    def deco(view):
        @wraps(view)
        @login_required
        def wrapper(request, *a, **k):
            if request.user.role not in roles:
                return HttpResponseForbidden("You do not have access to this page.")
            return view(request, *a, **k)
        return wrapper
    return deco


def update_flag(request):
    """Treasurer and auditor both review flagged cases: status + notes."""
    case = get_object_or_404(FlaggedCase, pk=request.POST.get("flag_id"))
    status = request.POST.get("status")
    if status in ("Open", "Cleared", "Escalated"):
        case.status, case.notes = status, request.POST.get("notes", "").strip()
        case.reviewed_by = request.user
        case.save()
        rules.refresh_compliance(case.member)
        messages.success(request, f"Case marked {status}.")


# ---------- login / sign up ----------
def index(request):
    if request.user.is_authenticated:
        return redirect("home")
    show = "login"
    if request.method == "POST":
        email = clean_email(request.POST.get("email"))

        pw = request.POST.get("password", "")
        if request.POST.get("action") == "signup":
            show = "signup"
            name = request.POST.get("name", "").strip()
            if pw != request.POST.get("password2"):
                messages.error(request, "The passwords do not match. Type them again.")
            elif len(pw) < 8:
                messages.error(request, "Use a password of at least 8 characters.")
            elif not name or not email:
                messages.error(request, "Fill in your name and email address.")
            elif User.objects.filter(email=email).exists():
                messages.error(request, "That email address already has an account.")
            else:
                u = User.objects.create_user(username=email, email=email, password=pw,
                                             first_name=name, role="member")
                MemberProfile.objects.create(user=u)
                messages.success(request, "Account created. You can log in now.")
                show = "login"
        else:
            user = authenticate(request, username=email, password=pw)
            if user:
                login(request, user)
                return redirect("home")
            messages.error(request, "Wrong email address or password.")
    return render(request, "index.html", {"show": show})


def logout_view(request):
    logout(request)
    return redirect("index")


@login_required
def home(request):
    return redirect(request.user.role)      # member / treasurer / auditor


# ---------- member ----------
@role_required("member")
def member(request):
    if request.method == "POST":
        amt = money(request.POST.get("amount"))
        try:
            due = date.fromisoformat(request.POST.get("due_date", ""))
        except ValueError:
            due = None
        purpose = request.POST.get("purpose", "").strip()
        if amt and due and purpose:
            loan = Loan.objects.create(member=request.user, amount=amt, purpose=purpose, due_date=due)
            rules.check_loan_request(loan)          # flagging engine runs immediately
            messages.success(request, "Request sent to the treasurer.")
        else:
            messages.error(request, "Enter an amount, a purpose and a due date.")
        return redirect("member")
    p = profile_of(request.user)
    loans = request.user.loans.all()
    outstanding = sum(l.balance for l in loans if l.status == "Approved")
    return render(request, "member.html", {"profile": p, "loans": loans, "outstanding": outstanding,
                                           "contributions": request.user.contributions.all()})


# ---------- treasurer ----------
@role_required("treasurer")
def treasurer(request):
    if request.method == "POST":
        act = request.POST.get("action")
        if act == "contribution":
            m = get_object_or_404(User, pk=request.POST.get("member"), role="member")
            amt = money(request.POST.get("amount"))
            try:
                d = date.fromisoformat(request.POST.get("date", ""))
            except ValueError:
                d = None
            if amt and d:
                c = Contribution.objects.create(member=m, amount=amt, date=d, recorded_by=request.user)
                profile_of(m).recalc()
                rules.check_contribution(c)
                messages.success(request, "Contribution recorded.")
            else:
                messages.error(request, "Enter a valid amount and date.")
        elif act == "decide":
            loan = get_object_or_404(Loan, pk=request.POST.get("loan_id"), status="Pending")
            loan.status = "Approved" if request.POST.get("decision") == "approve" else "Declined"
            loan.decided_by = request.user
            loan.save()
            messages.success(request, f"Loan {loan.status.lower()}.")
        elif act == "repayment":
            loan = get_object_or_404(Loan, pk=request.POST.get("loan_id"), status="Approved")
            amt = money(request.POST.get("amount"))
            if amt and amt <= loan.balance:
                Repayment.objects.create(loan=loan, amount=amt, date=timezone.localdate(), recorded_by=request.user)
                if loan.balance <= 0:
                    loan.status = "Repaid"
                    loan.save()
                messages.success(request, "Repayment recorded.")
            else:
                messages.error(request, "Enter an amount that is not more than the loan balance.")
        elif act == "update_flag":
            update_flag(request)
        return redirect("treasurer")
    rules.check_overdue()
    return render(request, "treasurer.html", {
        "members": User.objects.filter(role="member").order_by("first_name"),
        "pending": Loan.objects.filter(status="Pending").select_related("member__profile"),
        "active": Loan.objects.filter(status="Approved"),
        "cases": FlaggedCase.objects.select_related("member"),
        "today": timezone.localdate(),
    })


# ---------- committee / auditor ----------
@role_required("auditor")
def auditor(request):
    if request.method == "POST":
        if request.POST.get("action") == "update_flag":
            update_flag(request)
        return redirect("auditor")
    rules.check_overdue()
    s = lambda qs: qs.aggregate(t=Sum("amount"))["t"] or Decimal(0)
    pool = s(Contribution.objects.all()) + s(Repayment.objects.all()) - \
        s(Loan.objects.filter(status__in=["Approved", "Repaid"]))
    rows = Contribution.objects.annotate(m=TruncMonth("date")).values("m").annotate(t=Sum("amount")).order_by("m")
    chart = {"labels": [r["m"].strftime("%b %Y") for r in rows], "values": [float(r["t"]) for r in rows]}
    return render(request, "auditor.html", {
        "pool": pool, "active_loans": Loan.objects.filter(status="Approved").count(),
        "open_cases": FlaggedCase.objects.filter(status="Open").count(),
        "cases": FlaggedCase.objects.select_related("member"), "chart": chart})


# ---------- members list (treasurer + auditor only) ----------
@role_required("treasurer", "auditor")
def members(request):
    out = []
    for m in User.objects.filter(role="member").order_by("first_name"):
        p = profile_of(m)
        out.append({"user": m, "total": p.total_contributed, "limit": p.borrowing_limit,
                    "owed": sum(l.balance for l in m.loans.filter(status="Approved")),
                    "open_flags": m.flags.filter(status="Open").count(), "ok": p.is_compliant})
    return render(request, "members.html", {"rows": out})
