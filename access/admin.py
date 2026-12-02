from django.contrib import admin

from .models import InviteCode


@admin.register(InviteCode)
class InviteCodeAdmin(admin.ModelAdmin):
    list_display = ('display_code', 'note', 'available', 'expires_at', 'used_by', 'created_at')
    list_filter = ('created_at',)
    search_fields = ('note', 'used_by__username')
    fields = ('display_code', 'note', 'expires_at', 'created_by', 'created_at', 'used_by', 'used_at')
    readonly_fields = ('display_code', 'created_by', 'created_at', 'used_by', 'used_at')

    @admin.display(boolean=True, description='Available')
    def available(self, invite):
        return invite.is_available

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
