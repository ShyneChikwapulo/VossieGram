from django.urls import reverse

from news.moderation import can_moderate
from points import levels
from points.services import total_xp

# (label, url name to link to, url names that mark the item active, icon)
PRIMARY_ITEMS = (
    ('Home', 'index', {'index'}, 'home'),
    ('Campus', 'campus', {'campus'}, 'cap'),
    ('Library', 'library', {'library', 'library_book'}, 'book'),
    ('Leaderboard', 'leaderboard', {'leaderboard'}, 'trophy'),
    ('Messages', 'messages', {'messages'}, 'chat'),
)


def navigation(request):
    """Provide the sidebar and mobile menu items with their active state."""
    user = request.user
    if not user.is_authenticated:
        return {}

    match = request.resolver_match
    current = match.url_name if match else None
    viewed_profile = match.kwargs.get('pk') if match else None

    primary = [
        {
            'label': label,
            'url': reverse(url_name),
            'icon': icon,
            'active': current in active_names,
        }
        for label, url_name, active_names, icon in PRIMARY_ITEMS
    ]
    personal = [
        {
            'label': 'My profile',
            'url': reverse('profile', kwargs={'pk': user.username}),
            'icon': 'users',
            'active': current == 'profile' and viewed_profile == user.username,
        },
        {
            'label': 'Saved',
            'url': reverse('saved'),
            'icon': 'bookmark',
            'active': current == 'saved',
        },
        {
            'label': 'Settings',
            'url': reverse('settings'),
            'icon': 'settings',
            'active': current == 'settings',
        },
    ]
    if can_moderate(user):
        personal.insert(-1, {
            'label': 'Moderation',
            'url': reverse('moderation'),
            'icon': 'shield',
            'active': current in {'moderation', 'moderation-log'},
        })
    return {
        'nav_primary': primary,
        'nav_personal': personal,
        'nav_xp': levels.progress(total_xp(user)),
    }
