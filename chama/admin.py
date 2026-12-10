from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import AuditLog, Contribution, FlaggedCase, Loan, Repayment, RuleSetting, User


@admin.register(User)
class ChamaUserAdmin(UserAdmin):
    """Use this page to promote someone to treasurer or committee."""
    fieldsets = UserAdmin.fieldsets + (("Chama", {"fields": ("role",)}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("Chama", {"fields": ("role",)}),)
    list_display = ("username", "first_name", "role", "is_active")
    list_filter = ("role", "is_active")


class ReadOnlyAdmin(admin.ModelAdmin):
    """Money records are never edited or deleted from here (integrity)."""
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False


for model in (Contribution, Loan, Repayment, FlaggedCase, AuditLog):
    admin.site.register(model, ReadOnlyAdmin)
admin.site.register(RuleSetting)
