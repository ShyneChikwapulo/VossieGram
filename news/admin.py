from django.contrib import admin

from .models import Article, Topic


@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ('slug', 'label')


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ('title', 'source', 'published_at', 'hidden')
    list_filter = ('source', 'hidden', 'topics')
    search_fields = ('title', 'url')
    readonly_fields = ('url_hash', 'fetched_at')
    actions = ('hide_selected', 'show_selected')

    @admin.action(description='Hide selected articles from the feed')
    def hide_selected(self, request, queryset):
        count = queryset.update(hidden=True)
        self.message_user(request, f'Hid {count} article(s).')

    @admin.action(description='Show selected articles in the feed')
    def show_selected(self, request, queryset):
        count = queryset.update(hidden=False)
        self.message_user(request, f'Showed {count} article(s).')
