import uuid

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import FollowersCount, LikePost, Post, Profile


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


class LikePostViewTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.post = Post.objects.create(user='bob', image='post_images/test.jpg', caption='hi')
        self.client.force_login(self.alice)
        self.url = reverse('like-post')

    def test_get_is_not_allowed_and_changes_nothing(self):
        response = self.client.get(self.url, {'post_id': self.post.id})
        self.assertEqual(response.status_code, 405)
        self.post.refresh_from_db()
        self.assertEqual(self.post.num_of_likes, 0)

    def test_post_toggles_like_and_keeps_count_in_sync(self):
        self.client.post(self.url, {'post_id': self.post.id})
        self.post.refresh_from_db()
        self.assertEqual(self.post.num_of_likes, 1)
        self.assertTrue(
            LikePost.objects.filter(post_id=str(self.post.id), username='alice').exists()
        )
        self.client.post(self.url, {'post_id': self.post.id})
        self.post.refresh_from_db()
        self.assertEqual(self.post.num_of_likes, 0)
        self.assertFalse(LikePost.objects.exists())

    def test_unknown_post_returns_404(self):
        response = self.client.post(self.url, {'post_id': uuid.uuid4()})
        self.assertEqual(response.status_code, 404)

    def test_malformed_post_id_returns_404(self):
        response = self.client.post(self.url, {'post_id': 'not-a-uuid'})
        self.assertEqual(response.status_code, 404)

    def test_anonymous_user_is_redirected_and_nothing_changes(self):
        self.client.logout()
        response = self.client.post(self.url, {'post_id': self.post.id})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(LikePost.objects.count(), 0)


class LoginRedirectTests(TestCase):
    def test_anonymous_users_are_sent_to_the_login_page(self):
        login_url = reverse('login_or_register')
        urls = ['/', reverse('settings'), reverse('search'), reverse('Library'), reverse('book.html')]
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertRedirects(
                    response, f'{login_url}?next={url}', fetch_redirect_response=False
                )
