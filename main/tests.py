from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Profile


def make_user(username, password='pass12345!'):
    user = User.objects.create_user(username=username, password=password)
    Profile.objects.create(user=user, id_user=user.id)
    return user


class SearchViewTests(TestCase):
    def setUp(self):
        self.user = make_user('alice')
        make_user('alicia')
        make_user('bob')
        self.client.force_login(self.user)

    def test_get_renders_without_results(self):
        response = self.client.get(reverse('search'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['username_profile_list'], [])

    def test_post_returns_matching_profiles(self):
        response = self.client.post(reverse('search'), {'username': 'ali'})
        self.assertEqual(response.status_code, 200)
        names = sorted(p.user.username for p in response.context['username_profile_list'])
        self.assertEqual(names, ['alice', 'alicia'])
