import re

from django.conf import settings
from django.template import Context, Template
from django.test import SimpleTestCase

from main.templatetags.ui import ICON_PATHS


def render(source):
    return Template('{% load ui %}' + source).render(Context())


class IconTagTests(SimpleTestCase):
    def test_renders_a_decorative_inline_svg(self):
        html = render("{% icon 'home' %}")
        self.assertIn('<svg', html)
        self.assertIn('aria-hidden="true"', html)
        self.assertIn(ICON_PATHS['home'], html)

    def test_size_and_extra_classes_are_applied(self):
        html = render("{% icon 'heart' size=4 css_class='text-blue-700' %}")
        self.assertIn('h-4 w-4', html)
        self.assertNotIn('h-5', html)
        self.assertIn('text-blue-700', html)

    def test_unknown_icon_falls_back_instead_of_breaking_the_page(self):
        html = render("{% icon 'does-not-exist' %}")
        self.assertIn(ICON_PATHS['spark'], html)

    def test_untrusted_extra_classes_are_escaped(self):
        html = Template("{% load ui %}{% icon 'home' css_class=cls %}").render(
            Context({'cls': '"><script>alert(1)</script>'})
        )
        self.assertNotIn('<script>', html)
        self.assertIn('&lt;script&gt;', html)

    def test_every_icon_used_in_templates_exists(self):
        used = set()
        for folder in (settings.BASE_DIR / 'templates', settings.BASE_DIR / 'chat' / 'templates'):
            for path in folder.rglob('*.html'):
                used |= set(re.findall(r"{%\s*icon\s+['\"]([\w-]+)['\"]", path.read_text()))
        self.assertLessEqual(used, set(ICON_PATHS))
