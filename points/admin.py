from django.contrib import admin

from .models import XPAward


@admin.register(XPAward)
class XPAwardAdmin(admin.ModelAdmin):
    """The ledger is read-only here: awards are made by the site, not by hand."""

    list_display = ('user', 'reason', 'amount', 'key', 'created_at')
    list_filter = ('reason',)
    search_fields = ('user__username', 'key')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
