from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import FollowersCount, Profile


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


class FollowViewTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.client.force_login(self.alice)

    def test_follower_is_the_logged_in_user_not_the_form_value(self):
        make_user('carol')
        self.client.post(reverse('follow'), {'follower': 'bob', 'user': 'carol'})
        self.assertTrue(FollowersCount.objects.filter(follower='alice', user='carol').exists())
        self.assertFalse(FollowersCount.objects.filter(follower='bob').exists())

    def test_post_toggles_follow(self):
        url = reverse('follow')
        response = self.client.post(url, {'user': 'bob'})
        self.assertRedirects(
            response, reverse('profile', kwargs={'pk': 'bob'}), fetch_redirect_response=False
        )
        self.assertEqual(FollowersCount.objects.filter(follower='alice', user='bob').count(), 1)
        self.client.post(url, {'user': 'bob'})
        self.assertFalse(FollowersCount.objects.filter(follower='alice', user='bob').exists())

    def test_cannot_follow_yourself(self):
        self.client.post(reverse('follow'), {'user': 'alice'})
        self.assertFalse(FollowersCount.objects.exists())

    def test_cannot_follow_unknown_user(self):
        self.client.post(reverse('follow'), {'user': 'nobody'})
        self.assertFalse(FollowersCount.objects.exists())

    def test_get_does_not_change_anything(self):
        self.client.get(reverse('follow'), {'user': 'bob'})
        self.assertFalse(FollowersCount.objects.exists())
