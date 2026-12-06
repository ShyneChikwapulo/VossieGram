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
        for url in ('/', '/campus/', '/library/', '/leaderboard/', '/saved/', '/chat/messages/', '/profile/alice', '/settings/'):
            with self.subTest(url=url):
                self.assertIn(f'href="{url}"', html)

    def test_the_current_section_is_marked_for_assistive_technology(self):
        html = self.render('/library/')
        self.assertRegex(html, r'href="/library/"\s+aria-current="page"')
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


class AvatarPartialTests(TestCase):
    def render(self, **context):
        return render_to_string('components/avatar.html', context)

    def test_falls_back_to_initials_without_an_image(self):
        self.assertRegex(self.render(image=None, name='zoe'), r'>\s*ZO\s*</span>')

    def test_sizes(self):
        self.assertIn('h-10 w-10', self.render(image=None, name='zoe'))
        self.assertIn('h-16 w-16', self.render(image=None, name='zoe', large=True))
        self.assertIn('h-24 w-24', self.render(image=None, name='zoe', xlarge=True))


class FaviconTests(TestCase):
    def test_signed_in_pages_link_the_favicon(self):
        self.client.force_login(User.objects.create_user('alice', password='pass12345!'))
        self.assertContains(self.client.get('/campus/'), 'rel="icon" type="image/svg+xml" href="/static/favicon.svg"')

    def test_the_sign_in_page_links_the_favicon(self):
        self.assertContains(self.client.get('/login-or-register'), 'href="/static/favicon.svg"')
