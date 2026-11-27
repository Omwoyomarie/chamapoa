from django.contrib import admin
from .models import User, MemberProfile, Contribution, Loan, Repayment, FlaggedCase, Rule
for m in (User, MemberProfile, Contribution, Loan, Repayment, FlaggedCase, Rule):
    admin.site.register(m)
