"""A large, repeatable volume of synthetic data for load testing.

Rows are inserted in bulk, past the services, so this command keeps their rules itself: vote counters
match the votes, replies are one level deep and newer than what they answer.
"""
import random
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from chat.models import Thread
from main.models import Profile
from news.models import Article, ArticleVote, Bookmark, Comment, Topic, hash_url
from points import rules as xp_rules
from points.models import XPAward

User = get_user_model()

SOURCE = 'load'
USERNAME = r'^load_\d{6}$'
PASSWORD = 'vossiegram-load'
DAYS = 90
BATCH = 2000
TOPICS = ('web', 'python', 'devops', 'databases', 'security', 'ai', 'career')
SIZES = {'users': 2000, 'articles': 20000, 'votes': 100000, 'comments': 30000, 'saves': 10000, 'xp': 50000}


class Command(BaseCommand):
    help = 'Create a large volume of synthetic data for load testing (development only unless forced).'

    def add_arguments(self, parser):
        for name, size in SIZES.items():
            parser.add_argument(f'--{name}', type=int, default=size)
        parser.add_argument('--seed', type=int, default=1, help='The same seed gives the same data.')
        parser.add_argument('--password', help='Password for every load user.')
        parser.add_argument('--reset', action='store_true', help='Delete earlier load data first.')
        parser.add_argument('--force', action='store_true', help='Allow running with DEBUG=False.')

    def check_options(self, options):
        if not settings.DEBUG:
            if not options['force']:
                raise CommandError('seed_load is for development. Use --force to run it with DEBUG=False.')
            if not options['password'] or options['password'] == PASSWORD:
                raise CommandError('Outside development, pass --password with a private value.')
        if options['users'] < 2 or options['articles'] < 1:
            raise CommandError('Ask for at least 2 users and 1 article.')
        for name in ('votes', 'saves'):
            if options[name] > options['users'] * options['articles']:
                raise CommandError(f'Too many {name}: each person can have one per article.')

    @transaction.atomic
    def handle(self, *args, **options):
        self.check_options(options)
        existing = User.objects.filter(username__regex=USERNAME)
        if options['reset']:
            self.delete_load_data(existing)
        elif existing.exists():
            raise CommandError('Load data is already there. Use --reset to replace it.')

        rng = random.Random(options['seed'])
        now = timezone.now()
        users = self.create_users(options['users'], options['password'] or PASSWORD)
        votes = self.pick_pairs(rng, users, options['articles'], options['votes'])
        values = [ArticleVote.UP if rng.random() < 0.8 else ArticleVote.DOWN for _ in votes]
        articles = self.create_articles(rng, now, options['articles'], votes, values)
        ArticleVote.objects.bulk_create(
            (ArticleVote(user=user, article=articles[index], value=value)
             for (user, index), value in zip(votes, values)),
            batch_size=BATCH,
        )
        Bookmark.objects.bulk_create(
            (Bookmark(user=user, article=articles[index])
             for user, index in self.pick_pairs(rng, users, len(articles), options['saves'])),
            batch_size=BATCH,
        )
        self.create_comments(rng, now, users, articles, options['comments'])
        self.create_xp(rng, now, users, options['xp'])
        Thread.objects.bulk_create(
            (Thread(first_person=first, second_person=second) for first, second in zip(users[::2], users[1::2])),
            batch_size=BATCH,
        )
        summary = ', '.join(f'{options[name]} {name}' for name in SIZES)
        self.stdout.write(self.style.SUCCESS(f'Seeded {summary}.'))

    def delete_load_data(self, users):
        Thread.objects.filter(Q(first_person__in=users) | Q(second_person__in=users)).delete()
        articles = Article.objects.filter(source=SOURCE)
        # Deleted directly: the per-vote counter update is pointless for articles that are going too.
        votes = ArticleVote.objects.filter(article_id__in=articles.values('pk'))
        votes._raw_delete(votes.db)
        articles.delete()
        users.delete()

    def create_users(self, count, password):
        hashed = make_password(password)
        users = User.objects.bulk_create(
            (User(username=f'load_{number:06d}', password=hashed) for number in range(1, count + 1)),
            batch_size=BATCH,
        )
        # Bulk inserts send no signals, so the profiles are made here.
        Profile.objects.bulk_create((Profile(user=user, id_user=user.pk) for user in users), batch_size=BATCH)
        return users

    def pick_pairs(self, rng, users, articles, count):
        """Distinct (user, article index) pairs."""
        return [(users[n // articles], n % articles) for n in rng.sample(range(len(users) * articles), count)]

    def create_articles(self, rng, now, count, votes, values):
        ups, downs = [0] * count, [0] * count
        for (_, index), value in zip(votes, values):
            (ups if value == ArticleVote.UP else downs)[index] += 1
        # Newest first. The first is an hour old and gets the busy discussion.
        ages = [1] + sorted(rng.uniform(2, DAYS * 24) for _ in range(count - 1))
        articles = []
        for index, age in enumerate(ages):
            url = f'https://example.com/load/{index + 1}'
            articles.append(Article(
                source=SOURCE, external_id=f'load-{index + 1:06d}', url=url, url_hash=hash_url(url),
                title=f'Load test article {index + 1}', summary='Synthetic text for load testing.',
                published_at=now - timedelta(hours=age), upvotes=ups[index], downvotes=downs[index],
            ))
        articles = Article.objects.bulk_create(articles, batch_size=BATCH)
        topics = [Topic.objects.get_or_create(slug=slug, defaults={'label': slug.title()})[0] for slug in TOPICS]
        Link = Article.topics.through
        Link.objects.bulk_create(
            (Link(article=article, topic=rng.choice(topics)) for article in articles), batch_size=BATCH,
        )
        return articles

    def create_comments(self, rng, now, users, articles, count):
        def between(start):
            return start + (now - start) * rng.random()

        def comment(article, parent=None):
            return Comment(
                article=article, parent=parent, author=rng.choice(users), body='A synthetic comment for load testing.',
                created_at=between(parent.created_at if parent else article.published_at),
            )

        replies = count // 4
        busy = min(count // 10, 200)
        # Newer articles get more of the talk, as they would.
        targets = [articles[0]] * busy + [
            articles[int(len(articles) * rng.random() ** 3)] for _ in range(count - replies - busy)
        ]
        top = Comment.objects.bulk_create((comment(article) for article in targets), batch_size=BATCH)
        if top:
            parents = (rng.choice(top) for _ in range(replies))
            Comment.objects.bulk_create((comment(parent.article, parent) for parent in parents), batch_size=BATCH)

    def create_xp(self, rng, now, users, count):
        reasons = list(xp_rules.RULES)
        awards = []
        for number in range(count):
            reason = rng.choice(reasons)
            awards.append(XPAward(
                user=rng.choice(users), reason=reason, amount=xp_rules.RULES[reason].amount,
                key=f'load:{number}', created_at=now - timedelta(days=rng.uniform(0, DAYS)),
            ))
        XPAward.objects.bulk_create(awards, batch_size=BATCH)
