from django.contrib import admin

from .models import Article, ArticleVote, Bookmark, Comment, ModerationLog, Report, Topic


@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ('slug', 'label')


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ('title', 'source', 'published_at', 'upvotes', 'downvotes', 'hidden')
    list_filter = ('source', 'hidden', 'topics')
    search_fields = ('title', 'url')
    readonly_fields = ('url_hash', 'fetched_at', 'upvotes', 'downvotes')
    actions = ('hide_selected', 'show_selected')

    @admin.action(description='Hide selected articles from the feed')
    def hide_selected(self, request, queryset):
        count = queryset.update(hidden=True)
        self.message_user(request, f'Hid {count} article(s).')

    @admin.action(description='Show selected articles in the feed')
    def show_selected(self, request, queryset):
        count = queryset.update(hidden=False)
        self.message_user(request, f'Showed {count} article(s).')


class ReadOnlyAdmin(admin.ModelAdmin):
    """Votes and saves are made on the site; editing them by hand would put the counters out of step."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(ArticleVote)
class ArticleVoteAdmin(ReadOnlyAdmin):
    list_display = ('user', 'article', 'value', 'created_at')
    list_filter = ('value',)
    search_fields = ('user__username', 'article__title')


@admin.register(Bookmark)
class BookmarkAdmin(ReadOnlyAdmin):
    list_display = ('user', 'article', 'created_at')
    search_fields = ('user__username', 'article__title')


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    """Moderators can hide a comment by changing its state; the text itself is not editable here."""

    list_display = ('author', 'article', 'state', 'created_at')
    list_filter = ('state', 'created_at')
    search_fields = ('body', 'author__username', 'article__title')
    fields = ('article', 'author', 'parent', 'body', 'state', 'created_at')
    readonly_fields = ('article', 'author', 'parent', 'body', 'created_at')

    def has_add_permission(self, request):
        return False


@admin.register(Report)
class ReportAdmin(ReadOnlyAdmin):
    """Reports are made on the site and dealt with on the moderation page, not edited by hand."""

    list_display = ('target_kind', 'reason', 'status', 'reporter', 'created_at', 'reviewed_by')
    list_filter = ('status', 'reason')
    search_fields = ('details', 'reporter__username')


@admin.register(ModerationLog)
class ModerationLogAdmin(ReadOnlyAdmin):
    """The record of what moderators did, which nobody edits or deletes."""

    list_display = ('created_at', 'moderator', 'action', 'target_kind', 'target_id', 'summary')
    list_filter = ('action',)
    search_fields = ('summary', 'moderator__username')

    def has_delete_permission(self, request, obj=None):
        return False
