from django import template

from news import sources

register = template.Library()

# Tailwind only generates classes it can see written out in full, so each source's colours are
# listed here (this folder is an @source in static/src/app.css) rather than built from fragments.
BADGES = {
    'devto': 'bg-slate-900 text-white',
    'hackernews': 'bg-orange-500 text-white',
    'lobsters': 'bg-red-700 text-white',
    'freecodecamp': 'bg-indigo-700 text-white',
    'demo': 'bg-teal-700 text-white',
}
COVERS = {
    'devto': 'bg-linear-to-br from-slate-700 to-slate-900',
    'hackernews': 'bg-linear-to-br from-orange-400 to-orange-600',
    'lobsters': 'bg-linear-to-br from-red-500 to-red-800',
    'freecodecamp': 'bg-linear-to-br from-indigo-500 to-blue-800',
    'demo': 'bg-linear-to-br from-teal-500 to-teal-800',
}
DEFAULT_BADGE = 'bg-slate-500 text-white'
DEFAULT_COVER = 'bg-linear-to-br from-slate-400 to-slate-600'


@register.filter
def source_badge(source):
    return BADGES.get(source, DEFAULT_BADGE)


@register.filter
def source_cover(source):
    return COVERS.get(source, DEFAULT_COVER)


@register.filter
def source_initial(source):
    return sources.label(source)[:1].upper()
