from django.test import TestCase
from django.urls import reverse

from main.tests import make_user


class CampusPageTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.client.force_login(self.alice)

    def test_the_name_resolves_to_the_url(self):
        self.assertEqual(reverse('campus'), '/campus/')

    def test_it_needs_a_signed_in_user(self):
        self.client.logout()
        response = self.client.get('/campus/')
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login-or-register', response['Location'])

    def test_it_is_the_photo_feed(self):
        response = self.client.get('/campus/')
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'campus.html')
        self.assertIn('posts', response.context)

    def test_the_sidebar_marks_campus_as_current(self):
        self.assertRegex(self.client.get('/campus/').content.decode(), r'href="/campus/"\s+aria-current="page"')

    def test_the_old_home_address_points_at_campus_until_the_news_feed_replaces_it(self):
        self.assertRedirects(self.client.get('/'), '/campus/', fetch_redirect_response=False)

    def test_asking_to_follow_without_posting_returns_to_campus(self):
        self.assertRedirects(self.client.get(reverse('follow')), '/campus/', fetch_redirect_response=False)
