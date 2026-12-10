import re
from datetime import date
from decimal import Decimal

from django import forms
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email

from .models import User

MONEY = dict(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))


def normalize_contact(raw):
    c = (raw or "").strip().lower()
    if "@" not in c:
        c = re.sub(r"[\s\-()]", "", c)       # 0712 345 678 -> 0712345678
    return c


class SignupForm(forms.Form):
    full_name = forms.CharField(label="Full name", max_length=100)
    contact = forms.CharField(label="Email or phone number", max_length=150)
    password = forms.CharField(label="Password", strip=False)
    confirm = forms.CharField(label="Confirm password", strip=False)

    def clean_contact(self):
        c = normalize_contact(self.cleaned_data["contact"])
        if "@" in c:
            validate_email(c)
        elif not re.fullmatch(r"\+?\d{9,15}", c):
            raise ValidationError("Enter a valid email address or phone number.")
        if User.objects.filter(username=c).exists():
            raise ValidationError("An account with this email or phone number already exists.")
        return c

    def clean(self):
        data = super().clean()
        p, c = data.get("password"), data.get("confirm")
        if p and c and p != c:
            self.add_error("confirm", "The two passwords do not match.")
        if p:
            try:
                validate_password(p)
            except ValidationError as e:
                self.add_error("password", e)
        return data

    def save(self):
        d = self.cleaned_data
        # create_user HASHES the password. Role is ALWAYS member here, whatever the request says.
        return User.objects.create_user(
            username=d["contact"], password=d["password"], first_name=d["full_name"].strip(),
            email=d["contact"] if "@" in d["contact"] else "", role=User.MEMBER)


class ContributionForm(forms.Form):
    member = forms.ModelChoiceField(label="Member", queryset=User.objects.filter(role=User.MEMBER))
    amount = forms.DecimalField(label="Amount", **MONEY)
    date = forms.DateField(label="Date")
    note = forms.CharField(label="Note", required=False, max_length=200)

    def clean_date(self):
        d = self.cleaned_data["date"]
        if d > date.today():
            raise ValidationError("The date cannot be in the future.")
        return d


class LoanForm(forms.Form):
    amount = forms.DecimalField(label="Amount", **MONEY)
    purpose = forms.CharField(label="Purpose", max_length=200)
    due_date = forms.DateField(label="Due date")

    def clean_due_date(self):
        d = self.cleaned_data["due_date"]
        if d <= date.today():
            raise ValidationError("The due date must be in the future.")
        return d


class RepaymentForm(forms.Form):
    amount = forms.DecimalField(label="Repayment", **MONEY)


class ReviewForm(forms.Form):
    status = forms.ChoiceField(label="Decision", choices=[("Cleared", "Cleared"), ("Escalated", "Escalated")])
    notes = forms.CharField(label="Notes", max_length=1000)
