"""Synthetic articles for development and demos, so Home is populated without any network.

They are invented (nothing is copied from a real source), they link to example.com, which is
reserved for this kind of use, and they go through the same ingest as real articles.
"""
from datetime import timedelta

from django.utils import timezone

from .items import Item

DEMO_SOURCE = 'demo'

# (id, title, tags, summary, author, hours before "now"). Newest first.
DEMO_ARTICLES = (
    ('py-venv', 'A gentle introduction to Python virtual environments', ('python',),
     'Why every project deserves its own environment, and how to set one up in two minutes.', 'Alex Example', 2),
    ('css-grid', 'CSS Grid, one layout at a time', ('css', 'web'), '', '', 5),
    ('docker-multistage', 'Multi-stage Docker builds without the mystery', ('docker', 'devops'),
     'Smaller images, faster deploys, fewer surprises.', '', 9),
    ('sql-joins', 'SQL joins explained with a school timetable', ('sql', 'databases'), '', 'Sam Example', 14),
    ('sec-passwords', 'Why password managers beat clever passwords', ('security',),
     'A practical look at how credentials leak and what actually helps.', '', 20),
    ('ai-prompting', 'Prompting an LLM like you would brief a colleague', ('llm', 'ai'), '', 'Jo Example', 27),
    ('career-cv', 'Writing a first developer CV when you have no experience', ('career', 'resume'),
     'Projects, open source and honest descriptions beat a long skills list.', '', 33),
    ('py-pytest', 'Testing Python code with pytest, step by step', ('python', 'pytest'),
     'Fixtures, parametrisation and the habits that keep tests readable.', 'Kim Example', 40),
    ('web-js-async', 'Understanding async and await in JavaScript', ('javascript', 'web'), '', '', 47),
    ('devops-ci', 'A first CI pipeline for a small web app', ('devops', 'cicd'),
     'Run the tests on every push and catch problems before your teammates do.', '', 55),
    ('db-index', 'How a database index actually speeds up a query', ('database', 'postgres'), '', '', 62),
    ('sec-xss', 'Cross-site scripting: how it works and how to stop it', ('security', 'web'),
     'Escaping output by default is the single most useful habit.', 'Alex Example', 70),
    ('ai-embeddings', 'Embeddings in plain language', ('ai', 'machinelearning'),
     'What it means for text to become numbers, and why that is useful.', '', 78),
    ('career-interview', 'Preparing for your first technical interview', ('career', 'interview'),
     '', 'Sam Example', 86),
    ('py-dataclasses', 'Python dataclasses: less boilerplate, clearer code', ('python',), '', '', 94),
    ('web-a11y', 'Accessibility basics every front-end developer should know', ('web', 'frontend'),
     'Semantic HTML, keyboard support and sensible contrast cover most of the ground.', 'Jo Example', 102),
    ('devops-k8s', 'Kubernetes for the curious: pods, services and deployments', ('kubernetes', 'devops'),
     '', '', 110),
    ('db-migrations', 'Safe database migrations on a live system', ('databases', 'sql'),
     'Expand, copy, contract: the pattern that avoids downtime.', '', 118),
    ('sec-2fa', 'Two-factor authentication without the confusion', ('security',), '', 'Kim Example', 126),
    ('ai-eval', 'How to tell whether an AI answer is any good', ('ai',),
     'Simple checks that catch most mistakes before they reach users.', '', 134),
    ('career-oss', 'Your first open source contribution', ('career', 'opensource'), '', '', 142),
    ('web-fetch', 'Fetching data in the browser the modern way', ('web', 'javascript'),
     'A short tour of fetch, JSON and error handling.', '', 150),
    ('py-typing', 'Type hints in Python without the fear', ('python',), '', 'Alex Example', 158),
    ('devops-logs', 'Reading logs like a detective', ('devops', 'observability'), '', '', 166),
)
DEMO_COUNT = len(DEMO_ARTICLES)

# Who voted how on which article, so the Hot tab has something to show: a few older articles climb above
# newer unvoted ones, and one article is downvoted to the bottom. Keys are article ids from DEMO_ARTICLES.
DEMO_VOTES = {
    'docker-multistage': {'up': ['ada', 'kofi', 'thandi', 'miguel']},
    'sql-joins': {'up': ['ada', 'kofi', 'thandi']},
    'sec-passwords': {'up': ['kofi', 'thandi', 'miguel']},
    'ai-prompting': {'up': ['ada', 'miguel'], 'down': ['kofi']},
    'career-cv': {'up': ['ada', 'kofi', 'thandi', 'miguel']},
    'py-pytest': {'up': ['thandi']},
    'css-grid': {'down': ['ada', 'kofi']},
}

# Articles the demo users have saved, so the Saved page is not empty.
DEMO_SAVES = {
    'ada': ['sec-passwords', 'py-pytest', 'ai-eval'],
    'thandi': ['docker-multistage'],
}

# Conversations on the demo articles, oldest first, so every kind of thread shows on a fresh clone:
# a live exchange with replies, a deleted comment that still has a reply (a placeholder), and a comment
# a moderator hid (no trace). Each is (key, article id, author, key of the comment it replies to or None,
# text, state, hours ago); a comment is always newer than its article and than the comment it replies to.
DEMO_COMMENTS = (
    ('d1', 'docker-multistage', 'kofi', None,
     'Multi-stage builds took our image from 1.2 GB down to about 180 MB. Worth the hour it takes to set up.',
     'visible', 8),
    ('d2', 'docker-multistage', 'ada', 'd1',
     'Did you keep the build cache between CI runs? Ours only got fast after we added a registry cache.',
     'visible', 7),
    ('d3', 'docker-multistage', 'kofi', 'd1',
     'Yes, a registry cache. The first build is slow and every one after that takes seconds.', 'visible', 6),
    ('d4', 'docker-multistage', 'thandi', None, 'Posted this by mistake', 'deleted', 5),
    ('d5', 'docker-multistage', 'miguel', 'd4',
     'Fair point, though this is a good example for a Python app too.', 'visible', 4),
    ('d6', 'docker-multistage', 'miguel', None, 'Off-topic promotion that a moderator removed.', 'hidden', 3),
    ('q1', 'sql-joins', 'ada', None, 'The timetable analogy finally made LEFT JOIN click for me.', 'visible', 12),
    ('q2', 'sql-joins', 'thandi', 'q1',
     'Same here. The part about NULLs in the right-hand table was the key bit.', 'visible', 10),
    ('s1', 'sec-passwords', 'miguel', None,
     'We switched the whole class to a password manager after reading this.', 'visible', 18),
    ('c1', 'career-cv', 'thandi', None,
     'The advice about showing projects over listing skills matches what recruiters told us.', 'visible', 30),
    ('c2', 'career-cv', 'ada', 'c1',
     'Put the link to your repo in the first line of the CV, not at the bottom.', 'visible', 28),
    ('m1', 'sec-passwords', 'miguel', None,
     'Unrelated, but I am selling second-hand laptops. Message me for prices.', 'visible', 16),
)

# Open reports, so the moderation queue has something to show: (reporter, 'comment' or 'article',
# comment key or article id, reason, note). Nobody reports their own comment.
DEMO_REPORTS = (
    ('kofi', 'comment', 'm1', 'spam', 'Advertising, nothing to do with the article.'),
    ('thandi', 'comment', 'm1', 'spam', ''),
    ('thandi', 'article', 'css-grid', 'off_topic', ''),
)


class DemoProvider:
    name = DEMO_SOURCE
    requires_topic = False

    def __init__(self, now=None):
        self.now = now

    def fetch(self):
        now = self.now or timezone.now()
        return [
            Item(
                source=self.name,
                external_id=slug,
                title=title,
                url=f'https://example.com/demo/{slug}',
                published_at=now - timedelta(hours=hours),
                summary=summary,
                author=author,
                tags=tags,
            )
            for slug, title, tags, summary, author, hours in DEMO_ARTICLES
        ]
