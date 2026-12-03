"""The fixed set of topics articles are filed under."""
from .models import Topic

TOPICS = (
    ('web', 'Web'),
    ('python', 'Python'),
    ('devops', 'DevOps'),
    ('databases', 'Databases'),
    ('security', 'Security'),
    ('ai', 'AI'),
    ('career', 'Career'),
)


def ensure_topics():
    """Create any missing topic rows and return them as {slug: Topic}.

    A topic that already exists is left alone, so a label renamed in the admin sticks.
    """
    found = {topic.slug: topic for topic in Topic.objects.filter(slug__in=[slug for slug, _ in TOPICS])}
    for slug, label in TOPICS:
        if slug not in found:
            found[slug] = Topic.objects.create(slug=slug, label=label)
    return found
