from django.contrib import messages
from django.contrib.auth.models import User
from django.contrib.messages.storage.fallback import FallbackStorage
from django.template.loader import render_to_string
from django.test import RequestFactory, TestCase
from django.urls import resolve


def request_for(path, user):
    request = RequestFactory().get(path)
    request.user = user
    request.resolver_match = resolve(path)
    request.session = {}
    request._messages = FallbackStorage(request)
    return request


class BaseLayoutTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user('alice', password='pass12345!')

    def render(self, path='/', setup=None):
        request = request_for(path, self.alice)
        if setup:
            setup(request)
        return render_to_string('base.html', request=request)

    def test_sidebar_links_to_the_main_sections(self):
        html = self.render()
        for url in ('/', '/Library', '/chat/messages/', '/profile/alice', '/settings/'):
            with self.subTest(url=url):
                self.assertIn(f'href="{url}"', html)

    def test_the_current_section_is_marked_for_assistive_technology(self):
        html = self.render('/Library')
        self.assertRegex(html, r'href="/Library"\s+aria-current="page"')
        self.assertNotRegex(html, r'href="/chat/messages/"\s+aria-current="page"')

    def test_logout_is_a_post_form_with_a_csrf_token(self):
        html = self.render()
        self.assertRegex(html, r'<form action="/logout" method="post">\s*<input type="hidden" name="csrfmiddlewaretoken"')

    def test_composer_dialog_uploads_a_photo_with_a_caption(self):
        html = self.render()
        self.assertIn('<dialog id="composer"', html)
        self.assertIn('action="/upload"', html)
        self.assertIn('enctype="multipart/form-data"', html)
        self.assertIn('name="image_upload"', html)
        self.assertIn('name="caption"', html)

    def test_flash_messages_are_shown(self):
        html = self.render(setup=lambda r: messages.success(r, 'Post uploaded successfully!'))
        self.assertIn('Post uploaded successfully!', html)

    def test_search_box_submits_a_get_request_with_a_q_parameter(self):
        html = self.render()
        self.assertRegex(html, r'<form action="/search" method="get" role="search"')
        self.assertIn('name="q"', html)
