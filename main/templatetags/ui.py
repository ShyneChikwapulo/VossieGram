from datetime import timedelta

from django import template
from django.utils import timezone
from django.utils.html import format_html
from django.utils.timesince import timesince

register = template.Library()

ICON_PATHS = {
    'home': 'm3 10 9-7 9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1Z',
    'book': 'M12 5C8 2 3 4 3 4v15s5-2 9 1c4-3 9-1 9-1V4s-5-2-9 1Zm0 0v15',
    'chat': 'M21 11a9 9 0 0 1-9 9H4l-2 2V11a9 9 0 0 1 19 0Z',
    'news': 'M4 3h16v18H4zM8 7h8M8 11h8M8 15h3M8 18h8',
    'bookmark': 'M6 3h12v18l-6-4-6 4Z',
    'users': 'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8m8-7a4 4 0 0 1 0 8m5 9v-2a4 4 0 0 0-3-4',
    'user': 'M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8',
    'settings': 'm9 3-1 3-3 1-2 4 2 2v3l3 2 1 3h5l1-3 3-1 3-4-2-2V8l-3-2-1-3Zm3 6a3 3 0 1 1 0 6 3 3 0 0 1 0-6',
    'search': 'M21 21l-5-5m2-6a7 7 0 1 1-14 0 7 7 0 0 1 14 0',
    'plus': 'M12 5v14M5 12h14',
    'arrow': 'M5 12h14m-5-5 5 5-5 5',
    'heart': 'M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1.1-1.1a5.5 5.5 0 0 0-7.8 7.8L12 21l8.8-8.6a5.5 5.5 0 0 0 0-7.8Z',
    'send': 'm22 2-7 20-4-9L2 9Zm0 0L11 13',
    'image': 'M3 3h18v18H3Zm0 14 6-6 5 5 3-3 4 4M8 7h.01',
    'spark': 'm12 3 3 6 6 3-6 3-3 6-3-6-6-3 6-3Z',
    'cap': 'm2 9 10-5 10 5-10 5Zm4 3v6c4 3 8 3 12 0v-6m4-3v8',
    'chevron': 'm9 5 7 7-7 7',
    'check': 'm5 12 4 4L19 6',
    'close': 'M6 6l12 12M18 6 6 18',
    'download': 'M12 3v12m0 0 4-4m-4 4-4-4M4 21h16',
    'logout': 'M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9',
    'trophy': 'M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0ZM17 5h3v2a3 3 0 0 1-3 3M7 5H4v2a3 3 0 0 0 3 3',
    'bookmark': 'M6 3h12a1 1 0 0 1 1 1v17l-7-4-7 4V4a1 1 0 0 1 1-1Z',
    'arrow-up': 'M12 19V5M5 12l7-7 7 7',
    'arrow-down': 'M12 5v14M19 12l-7 7-7-7',
    'comment': 'M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2Z',
    'shield': 'M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6Zm-3 9 2 2 4-4',
}

DEFAULT_ICON = 'spark'

# Literal class names so Tailwind's source scan generates every size.
SIZES = {
    4: 'h-4 w-4',
    5: 'h-5 w-5',
    6: 'h-6 w-6',
    8: 'h-8 w-8',
    9: 'h-9 w-9',
    12: 'h-12 w-12',
}


@register.simple_tag
def icon(name, size=5, css_class=''):
    """Render an inline SVG icon from the registry above."""
    path = ICON_PATHS.get(name, ICON_PATHS[DEFAULT_ICON])
    size_classes = SIZES.get(size, SIZES[5])
    return format_html(
        '<svg class="{} shrink-0 {}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<path d="{}"/></svg>',
        size_classes,
        css_class,
        path,
    )


@register.filter
def time_ago(value):
    """Short relative time such as '3 hours ago'."""
    if value is None:
        return ''
    if timezone.now() - value < timedelta(minutes=1):
        return 'Just now'
    # timesince joins the number and unit with a non-breaking space; use a plain one.
    label = timesince(value, depth=1).replace('\xa0', ' ')
    return f'{label} ago'
