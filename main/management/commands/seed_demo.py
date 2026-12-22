import io
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from PIL import Image, ImageDraw

from access.models import InviteCode
from chat.models import ChatMessage, Thread
from main.models import FollowersCount, LikePost, Post
from news import reporting
from news import service as news_service
from news.demo import DEMO_COMMENTS, DEMO_REPORTS, DEMO_SAVES, DEMO_SOURCE, DEMO_VOTES, DemoProvider
from news.models import Article, ArticleVote, Bookmark, Comment, Report
from news.votes import cast_vote
from points import rules as xp_rules
from points.services import award as award_xp

User = get_user_model()

DEMO_PASSWORD = 'vossiegram-demo'
DEMO_INVITE_NOTE = 'Demo invite'
DEMO_INVITE_COUNT = 2
DEMO_MODERATOR = 'ada'
# Days of earlier activity per demo user (one award a day, starting 8 days back), so
# the all-time leaderboard shows a spread of levels while this week's stays even.
DEMO_HISTORY = {'ada': 12, 'kofi': 25, 'thandi': 45, 'miguel': 5}

DEMO_USERS = [
    {
        'username': 'ada',
        'bio': 'Street food and sunsets.',
        'location': 'Lagos',
        'colors': ((255, 138, 101), (255, 209, 128)),
        'captions': ['Golden hour on the island.', 'Suya night with friends.'],
    },
    {
        'username': 'kofi',
        'bio': 'Football, jollof and bad puns.',
        'location': 'Accra',
        'colors': ((79, 195, 247), (129, 199, 132)),
        'captions': ['Match day vibes.', 'Beach after work.'],
    },
    {
        'username': 'thandi',
        'bio': 'Trail runner. Coffee first.',
        'location': 'Cape Town',
        'colors': ((186, 104, 200), (240, 98, 146)),
        'captions': ['Lions Head at sunrise.', 'Post-run flat white.'],
    },
    {
        'username': 'miguel',
        'bio': 'Photographer, always chasing light.',
        'location': 'Nairobi',
        'colors': ((38, 198, 218), (255, 241, 118)),
        'captions': ['Early morning market.', 'Rooftop evening.'],
    },
]

FOLLOWS = [
    ('ada', 'kofi'),
    ('kofi', 'ada'),
    ('thandi', 'ada'),
    ('thandi', 'kofi'),
    ('miguel', 'thandi'),
    ('ada', 'miguel'),
    ('kofi', 'miguel'),
]

CONVERSATION = [
    ('ada', 'Did you see the match last night?'),
    ('kofi', 'Of course. What a goal!'),
    ('ada', 'We should watch the next one together.'),
    ('kofi', 'Deal. Your place or mine?'),
]


def gradient_image(start, end, size=800):
    """Return JPEG bytes of a vertical gradient between two RGB colours."""
    image = Image.new('RGB', (size, size))
    draw = ImageDraw.Draw(image)
    for y in range(size):
        ratio = y / (size - 1)
        colour = tuple(round(a + (b - a) * ratio) for a, b in zip(start, end))
        draw.line([(0, y), (size, y)], fill=colour)
    buffer = io.BytesIO()
    image.save(buffer, 'JPEG', quality=85)
    return buffer.getvalue()


class Command(BaseCommand):
    help = (
        'Create synthetic demo users, posts, follows, likes, XP, news articles, a conversation and open invite codes '
        '(development only).'
    )

    def add_arguments(self, parser):
        parser.add_argument('--reset', action='store_true', help='Delete the demo users and recreate them.')
        parser.add_argument('--force', action='store_true', help='Allow running with DEBUG=False.')

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG and not options['force']:
            raise CommandError('seed_demo is for development. Use --force to run it with DEBUG=False.')

        names = [spec['username'] for spec in DEMO_USERS]
        existing = User.objects.filter(username__in=names)
        if existing.exists():
            if not options['reset']:
                self.stdout.write('Demo data already present; use --reset to recreate it.')
                self.seed_invites(reset=False)
                self.seed_news(reset=False)
                return
            Thread.objects.filter(Q(first_person__in=existing) | Q(second_person__in=existing)).delete()
            existing.delete()

        users = {spec['username']: self.create_user(spec) for spec in DEMO_USERS}

        for follower, followed in FOLLOWS:
            FollowersCount.objects.create(follower=users[follower], user=users[followed])

        ordered = [users[name] for name in names]
        for post in Post.objects.filter(user__in=ordered).select_related('user'):
            position = names.index(post.user.username)
            for offset in (1, 2):
                LikePost.objects.create(post=post, user=ordered[(position + offset) % len(ordered)])
            Post.objects.filter(pk=post.pk).update(num_of_likes=2)

        self.seed_xp(users)

        thread = Thread.objects.create(first_person=users['ada'], second_person=users['kofi'])
        for sender, text in CONVERSATION:
            ChatMessage.objects.create(thread=thread, user=users[sender], message=text)

        self.stdout.write(self.style.SUCCESS(
            f'Seeded {len(users)} demo users (password: {DEMO_PASSWORD}).'
        ))
        self.seed_invites(reset=options['reset'])
        self.seed_news(reset=options['reset'])

    def seed_invites(self, reset):
        """Keep a couple of open demo invite codes, so a fresh database can be signed up to."""
        demo = InviteCode.objects.filter(note=DEMO_INVITE_NOTE)
        if reset:
            demo.delete()
        for _ in range(DEMO_INVITE_COUNT - demo.available().count()):
            InviteCode.objects.create(note=DEMO_INVITE_NOTE)
        self.stdout.write('Open invite codes for sign-up:')
        for invite in demo.available():
            self.stdout.write(f'  {invite.display_code}')

    def seed_news(self, reset):
        """Synthetic news articles (source 'demo', linking to example.com), so Home is populated offline.

        They go through the real ingest. A re-run adds nothing and keeps their dates, and --reset
        recreates only these; articles from the real sources are never touched.
        """
        demo = Article.objects.filter(source=DEMO_SOURCE)
        if reset:
            demo.delete()
        news_service.ingest([DemoProvider()])
        self.seed_news_engagement()
        self.stdout.write(f'Demo news articles: {demo.count()}')

    def seed_news_engagement(self):
        """Demo votes and saves, made through the real vote service so the counters are exactly right.

        Voting is a toggle, so a vote is only cast when that person has not already voted; a re-run
        adds what is missing and changes nothing else. Demo votes earn no XP, which keeps the demo
        leaderboard as designed.
        """
        users = {user.username: user for user in User.objects.filter(username__in=[spec['username'] for spec in DEMO_USERS])}
        articles = {article.external_id: article for article in Article.objects.filter(source=DEMO_SOURCE)}
        for slug, by_direction in DEMO_VOTES.items():
            article = articles.get(slug)
            for direction, usernames in by_direction.items():
                value = ArticleVote.UP if direction == 'up' else ArticleVote.DOWN
                for username in usernames:
                    user = users.get(username)
                    if article is None or user is None:
                        continue
                    if not ArticleVote.objects.filter(user=user, article=article).exists():
                        cast_vote(user, article, value)
        for username, slugs in DEMO_SAVES.items():
            for slug in slugs:
                if username in users and slug in articles:
                    Bookmark.objects.get_or_create(user=users[username], article=articles[slug])
        comments = self.seed_news_comments(users, articles)
        self.seed_reports(users, articles, comments)
        self.seed_moderator(users)

    def seed_news_comments(self, users, articles):
        """Demo conversations on the demo articles, with dates that fit (after the article and the comment replied to).

        They are created directly and validated like any comment, not through the posting service: its
        limits are about live users, and this way they can be dated. A re-run recognises its own comments by
        article, author and text and adds only what is missing. They earn no XP.
        """
        now = timezone.now()
        made = {}
        for key, slug, username, reply_to, body, state, hours_ago in DEMO_COMMENTS:
            article, author = articles.get(slug), users.get(username)
            if article is None or author is None:
                continue
            comment = Comment.objects.filter(article=article, author=author, body=body).first()
            if comment is None:
                comment = Comment(
                    article=article, author=author, parent=made.get(reply_to), body=body, state=state,
                    created_at=now - timedelta(hours=hours_ago),
                )
                comment.full_clean()
                comment.save()
            made[key] = comment
        return made

    def seed_reports(self, users, articles, comments):
        """Open reports made through the real service. A report that already exists is left as it is,
        so a re-run never reopens one a moderator has dealt with.
        """
        for username, kind, key, reason, details in DEMO_REPORTS:
            reporter = users.get(username)
            target = (comments if kind == 'comment' else articles).get(key)
            if reporter is None or target is None:
                continue
            if Report.objects.filter(reporter=reporter, **{kind: target}).exists():
                continue
            report = reporting.report_comment if kind == 'comment' else reporting.report_article
            report(reporter, target.pk, reason, details)

    def seed_moderator(self, users):
        """Let one demo user moderate, in development only: the demo password is public, so a forced
        seed anywhere else must not hand out moderation.
        """
        user = users.get(DEMO_MODERATOR)
        if user is None or not settings.DEBUG:
            return
        user.is_staff = True
        user.save(update_fields=['is_staff'])
        user.user_permissions.add(
            Permission.objects.get(codename='can_moderate', content_type__app_label='news')
        )
        self.stdout.write(f'{DEMO_MODERATOR} can moderate: see /moderation/')

    def seed_xp(self, users):
        """Award XP through the real service, with the same keys the views use.

        On top of that, each user gets earlier activity (see DEMO_HISTORY) so the demo
        leaderboard has levels worth looking at.
        """
        for post in Post.objects.filter(user__in=users.values()).select_related('user'):
            award_xp(post.user, xp_rules.POST_CREATED, key=f'post:{post.pk}')
            for like in LikePost.objects.filter(post=post).exclude(user=post.user):
                award_xp(post.user, xp_rules.LIKE_RECEIVED, key=f'like:{post.pk}:{like.user_id}')

        now = timezone.now()
        for username, days in DEMO_HISTORY.items():
            for index in range(days):
                award_xp(
                    users[username], xp_rules.POST_CREATED,
                    key=f'seed-history:{username}:{index}', when=now - timedelta(days=8 + index),
                )

    def create_user(self, spec):
        user = User.objects.create_user(username=spec['username'], password=DEMO_PASSWORD)
        profile = user.profile
        profile.bio = spec['bio']
        profile.location = spec['location']
        profile.save()

        start, end = spec['colors']
        for index, caption in enumerate(spec['captions']):
            colours = (start, end) if index == 0 else (end, start)
            Post.objects.create(
                user=user,
                caption=caption,
                image=ContentFile(
                    gradient_image(*colours),
                    name=f"seed-{spec['username']}-{index + 1}.jpg",
                ),
            )
        return user
