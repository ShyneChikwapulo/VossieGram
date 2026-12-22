"""The places articles come from. Keys are stored on each article; labels are shown to people."""

LABELS = {
    'devto': 'DEV',
    'hackernews': 'Hacker News',
    'lobsters': 'Lobsters',
    'freecodecamp': 'freeCodeCamp',
    'demo': 'Demo',
    'load': 'Load test',
}


def label(key):
    return LABELS.get(key, key)
