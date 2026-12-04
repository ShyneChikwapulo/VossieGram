import io
import tempfile
import uuid
from datetime import timedelta

from django.contrib.auth.models import User
from django.contrib.messages import get_messages
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, connection, transaction
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from access.models import InviteCode

from .models import FollowersCount, LikePost, Post, Profile


def make_user(username, password='pass12345!'):
    user = User.objects.create_user(username=username, password=password)
    return user


class SearchViewTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        make_user('alicia')
        make_user('bob')
        self.client.force_login(self.alice)

    def search(self, query=None):
        params = {} if query is None else {'q': query}
        return self.client.get(reverse('search'), params)

    def usernames(self, response):
        return [profile.user.username for profile in response.context['results']]

    def test_without_a_query_shows_the_prompt_and_no_results(self):
        response = self.search()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['results'], [])
        self.assertContains(response, 'Search for people by username')

    def test_blank_query_counts_as_no_query(self):
        response = self.search('   ')
        self.assertEqual(response.context['results'], [])
        self.assertContains(response, 'Search for people by username')

    def test_matches_usernames_case_insensitively_in_alphabetical_order(self):
        response = self.search('ALI')
        self.assertEqual(self.usernames(response), ['alice', 'alicia'])
        self.assertContains(response, '2 results')

    def test_shows_the_query_and_links_to_each_profile(self):
        response = self.search('bob')
        self.assertContains(response, 'Results for')
        self.assertContains(response, 'href="/profile/bob"')
        self.assertContains(response, '1 result<')

    def test_no_matches_says_so(self):
        self.assertContains(self.search('zzz'), 'No people found')

    def test_header_search_box_keeps_the_query(self):
        self.assertContains(self.search('ali'), 'value="ali"')

    def test_query_is_escaped(self):
        response = self.search('<script>alert(1)</script>')
        self.assertNotContains(response, '<script>alert(1)</script>')

    def test_results_are_capped(self):
        for i in range(35):
            User.objects.create(username=f'zed{i:02d}')
        self.assertEqual(len(self.search('zed').context['results']), 30)


class FollowViewTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.client.force_login(self.alice)

    def test_follower_is_the_logged_in_user_not_the_form_value(self):
        make_user('carol')
        self.client.post(reverse('follow'), {'follower': 'bob', 'user': 'carol'})
        self.assertTrue(FollowersCount.objects.filter(follower__username='alice', user__username='carol').exists())
        self.assertFalse(FollowersCount.objects.filter(follower__username='bob').exists())

    def test_post_toggles_follow(self):
        url = reverse('follow')
        response = self.client.post(url, {'user': 'bob'})
        self.assertRedirects(
            response, reverse('profile', kwargs={'pk': 'bob'}), fetch_redirect_response=False
        )
        self.assertEqual(FollowersCount.objects.filter(follower__username='alice', user__username='bob').count(), 1)
        self.client.post(url, {'user': 'bob'})
        self.assertFalse(FollowersCount.objects.filter(follower__username='alice', user__username='bob').exists())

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
        self.post = Post.objects.create(user=make_user('bob'), image='post_images/test.jpg', caption='hi')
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
            LikePost.objects.filter(post=self.post, user=self.alice).exists()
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
        urls = ['/', reverse('campus'), reverse('settings'), reverse('search'), reverse('library'), '/library/openstax/algebra-1']
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertRedirects(
                    response, f'{login_url}?next={url}', fetch_redirect_response=False
                )


def image_file(name='pic.png'):
    buffer = io.BytesIO()
    Image.new('RGB', (1, 1)).save(buffer, 'PNG')
    return SimpleUploadedFile(name, buffer.getvalue(), content_type='image/png')


class UploadViewTests(TestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        self.enterContext(override_settings(MEDIA_ROOT=media.name))
        self.alice = make_user('alice')
        self.client.force_login(self.alice)
        self.url = reverse('upload')

    def test_valid_image_creates_a_post_owned_by_the_logged_in_user(self):
        response = self.client.post(self.url, {'image_upload': image_file(), 'caption': 'hello'})
        self.assertRedirects(response, '/campus/', fetch_redirect_response=False)
        post = Post.objects.get()
        self.assertEqual(post.user, self.alice)
        self.assertEqual(post.caption, 'hello')

    def test_caption_is_optional(self):
        self.client.post(self.url, {'image_upload': image_file()})
        self.assertEqual(Post.objects.count(), 1)

    def test_missing_image_creates_nothing_and_explains_why(self):
        response = self.client.post(self.url, {'caption': 'no image'})
        self.assertEqual(Post.objects.count(), 0)
        texts = [str(m) for m in get_messages(response.wsgi_request)]
        self.assertIn('You must select an image to upload!', texts)

    def test_non_image_file_is_rejected(self):
        evil = SimpleUploadedFile('evil.html', b'<script>alert(1)</script>', content_type='text/html')
        self.client.post(self.url, {'image_upload': evil, 'caption': 'x'})
        self.assertEqual(Post.objects.count(), 0)

    def test_get_does_not_create_anything(self):
        response = self.client.get(self.url)
        self.assertRedirects(response, '/campus/', fetch_redirect_response=False)
        self.assertEqual(Post.objects.count(), 0)

    def test_oversized_image_is_rejected(self):
        big = SimpleUploadedFile('big.png', b'0' * (5 * 1024 * 1024 + 1), content_type='image/png')
        response = self.client.post(self.url, {'image_upload': big, 'caption': 'x'})
        self.assertEqual(Post.objects.count(), 0)
        texts = [str(m) for m in get_messages(response.wsgi_request)]
        self.assertIn('Images must be 5 MB or smaller.', texts)


class IndexViewTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.authors = [make_user(f'author{i}') for i in range(3)]
        for author in self.authors:
            FollowersCount.objects.create(follower=self.alice, user=author)
        self.client.force_login(self.alice)

    def add_posts(self, count, start=0):
        for i in range(start, start + count):
            Post.objects.create(
                user=self.authors[i % len(self.authors)],
                image='post_images/test.jpg',
                caption=f'post {i}',
            )

    def count_queries(self):
        with CaptureQueriesContext(connection) as context:
            response = self.client.get('/campus/')
        self.assertEqual(response.status_code, 200)
        return len(context)

    def test_feed_has_followed_users_posts_newest_first(self):
        stranger = make_user('stranger')
        self.add_posts(3)
        Post.objects.create(
            user=stranger, image='post_images/test.jpg', caption='not followed'
        )
        response = self.client.get('/campus/', {'feed': 'following'})
        captions = [post.caption for post in response.context['posts']]
        self.assertEqual(captions, ['post 2', 'post 1', 'post 0'])

    def test_posts_carry_their_authors_profile_image(self):
        self.add_posts(1)
        response = self.client.get('/campus/')
        post = response.context['posts'][0]
        self.assertEqual(post.profile_image, self.authors[0].profile.profileimg)

    def test_suggestions_exclude_self_and_followed_users_and_are_capped(self):
        for i in range(6):
            make_user(f'stranger{i}')
        response = self.client.get('/campus/')
        suggested = [p.user.username for p in response.context['suggestions_username_profile_list']]
        self.assertEqual(len(suggested), 4)
        self.assertTrue(all(name.startswith('stranger') for name in suggested))

    def test_query_count_does_not_grow_with_posts_or_users(self):
        self.add_posts(3)
        make_user('stranger0')
        few = self.count_queries()
        self.add_posts(12, start=3)
        for i in range(1, 8):
            make_user(f'stranger{i}')
        self.assertEqual(self.count_queries(), few)

    def test_user_following_nobody_sees_an_empty_following_feed(self):
        FollowersCount.objects.all().delete()
        self.add_posts(2)
        response = self.client.get('/campus/', {'feed': 'following'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['posts'], [])


class PostModelTests(TestCase):
    def test_created_at_defaults_to_a_timezone_aware_value(self):
        self.assertTrue(timezone.is_aware(Post().created_at))


class ProfileCreationTests(TestCase):
    def test_every_new_user_gets_a_profile(self):
        user = User.objects.create_user('dana', password='pass12345!')
        self.assertEqual(user.profile.id_user, user.id)

    def test_superusers_get_a_profile_too(self):
        admin = User.objects.create_superuser('root', 'root@example.com', 'pass12345!')
        self.assertTrue(Profile.objects.filter(user=admin).exists())

    def test_signup_creates_exactly_one_profile_and_redirects_to_settings(self):
        invite = InviteCode.objects.create()
        response = self.client.post(reverse('login_or_register'), {
            'signup': '',
            'invite_code': invite.code,
            'username': 'erin',
            'email': 'erin@example.com',
            'password': 'pass12345!',
            'password2': 'pass12345!',
        })
        self.assertRedirects(response, reverse('settings'), fetch_redirect_response=False)
        self.assertEqual(Profile.objects.filter(user__username='erin').count(), 1)


class RelationBehaviourTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.post = Post.objects.create(user=self.bob, image='post_images/test.jpg', caption='hi')

    def test_post_str_shows_the_author_username(self):
        self.assertEqual(str(self.post), 'bob')

    def test_deleting_a_user_removes_their_likes_and_follows(self):
        LikePost.objects.create(post=self.post, user=self.alice)
        FollowersCount.objects.create(follower=self.alice, user=self.bob)
        self.alice.delete()
        self.assertEqual(LikePost.objects.count(), 0)
        self.assertEqual(FollowersCount.objects.count(), 0)
        self.assertEqual(Post.objects.count(), 1)

    def test_deleting_an_author_removes_their_posts_and_the_likes_on_them(self):
        LikePost.objects.create(post=self.post, user=self.alice)
        self.bob.delete()
        self.assertEqual(Post.objects.count(), 0)
        self.assertEqual(LikePost.objects.count(), 0)


class ProfileViewTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.client.force_login(self.alice)

    def test_unknown_profile_returns_404(self):
        response = self.client.get(reverse('profile', kwargs={'pk': 'nobody'}))
        self.assertEqual(response.status_code, 404)

    def test_profile_shows_counts_and_follow_state(self):
        FollowersCount.objects.create(follower=self.alice, user=self.bob)
        Post.objects.create(user=self.bob, image='post_images/test.jpg', caption='hi')
        response = self.client.get(reverse('profile', kwargs={'pk': 'bob'}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['button_text'], 'Unfollow')
        self.assertEqual(response.context['user_followers'], 1)
        self.assertEqual(response.context['user_following'], 0)
        self.assertEqual(response.context['user_post_length'], 1)


class FeedRenderingTests(TestCase):
    def test_feed_shows_the_post_and_links_to_its_author(self):
        alice, bob = make_user('alice'), make_user('bob')
        FollowersCount.objects.create(follower=alice, user=bob)
        Post.objects.create(user=bob, image='post_images/test.jpg', caption='hello feed')
        self.client.force_login(alice)
        response = self.client.get('/campus/')
        self.assertContains(response, '/profile/bob')
        self.assertContains(response, 'hello feed')


class ConstraintTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.post = Post.objects.create(user=self.bob, image='post_images/test.jpg', caption='hi')

    def test_a_user_can_like_a_post_only_once(self):
        LikePost.objects.create(post=self.post, user=self.alice)
        with self.assertRaises(IntegrityError), transaction.atomic():
            LikePost.objects.create(post=self.post, user=self.alice)

    def test_a_follow_pair_can_exist_only_once(self):
        FollowersCount.objects.create(follower=self.alice, user=self.bob)
        with self.assertRaises(IntegrityError), transaction.atomic():
            FollowersCount.objects.create(follower=self.alice, user=self.bob)

    def test_following_in_both_directions_is_allowed(self):
        FollowersCount.objects.create(follower=self.alice, user=self.bob)
        FollowersCount.objects.create(follower=self.bob, user=self.alice)
        self.assertEqual(FollowersCount.objects.count(), 2)

    def test_nobody_can_follow_themselves(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            FollowersCount.objects.create(follower=self.alice, user=self.alice)


class FeedTabsTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.carol = make_user('carol')
        FollowersCount.objects.create(follower=self.alice, user=self.bob)
        self.make_post(self.alice, 'mine')
        self.make_post(self.bob, 'followed')
        self.make_post(self.carol, 'stranger')
        self.client.force_login(self.alice)

    def make_post(self, user, caption):
        return Post.objects.create(user=user, image='post_images/test.jpg', caption=caption)

    def captions(self, **params):
        response = self.client.get('/campus/', params)
        return sorted(post.caption for post in response.context['posts'])

    def test_for_you_is_the_default_and_shows_everyone(self):
        self.assertEqual(self.captions(), ['followed', 'mine', 'stranger'])

    def test_following_shows_followed_users_and_your_own_posts(self):
        self.assertEqual(self.captions(feed='following'), ['followed', 'mine'])

    def test_unknown_feed_value_falls_back_to_for_you(self):
        self.assertEqual(len(self.captions(feed='bogus')), 3)

    def test_context_reports_the_active_feed(self):
        self.assertEqual(self.client.get('/campus/').context['active_feed'], 'for_you')
        response = self.client.get('/campus/', {'feed': 'following'})
        self.assertEqual(response.context['active_feed'], 'following')


class FeedOrderingTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.client.force_login(self.alice)

    def posts(self):
        return self.client.get('/campus/').context['posts']

    def test_newest_post_comes_first(self):
        now = timezone.now()
        for minutes, caption in enumerate(['oldest', 'middle', 'newest']):
            Post.objects.create(
                user=self.bob,
                image='post_images/test.jpg',
                caption=caption,
                created_at=now + timedelta(minutes=minutes),
            )
        self.assertEqual([post.caption for post in self.posts()], ['newest', 'middle', 'oldest'])

    def test_feed_is_capped_to_the_latest_posts(self):
        now = timezone.now()
        Post.objects.bulk_create([
            Post(
                user=self.bob,
                image='post_images/test.jpg',
                caption=f'p{i}',
                created_at=now - timedelta(minutes=i),
            )
            for i in range(55)
        ])
        captions = [post.caption for post in self.posts()]
        self.assertEqual(len(captions), 50)
        self.assertIn('p0', captions)
        self.assertNotIn('p54', captions)

    def test_liked_posts_are_marked_for_the_current_user_only(self):
        liked = Post.objects.create(user=self.bob, image='post_images/test.jpg', caption='liked one')
        Post.objects.create(user=self.bob, image='post_images/test.jpg', caption='not liked')
        LikePost.objects.create(post=liked, user=self.alice)
        LikePost.objects.create(post=liked, user=self.bob)
        flags = {post.caption: post.liked for post in self.posts()}
        self.assertEqual(flags, {'liked one': True, 'not liked': False})


class HomePageTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.client.force_login(self.alice)

    def make_post(self, caption='hello world'):
        return Post.objects.create(user=self.bob, image='post_images/test.jpg', caption=caption)

    def get(self, **params):
        return self.client.get('/campus/', params)

    def test_uses_the_base_layout(self):
        response = self.get()
        self.assertTemplateUsed(response, 'campus.html')
        self.assertTemplateUsed(response, 'base.html')

    def test_greets_the_user_by_name(self):
        self.assertContains(self.get(), 'Good to see you, alice')

    def test_newest_post_is_listed_first(self):
        old = self.make_post('older post')
        self.make_post('newer post')
        Post.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=1))
        html = self.get().content.decode()
        self.assertLess(html.index('newer post'), html.index('older post'))

    def test_posts_show_how_long_ago_they_were_shared(self):
        post = self.make_post()
        Post.objects.filter(pk=post.pk).update(created_at=timezone.now() - timedelta(hours=3, minutes=10))
        self.assertContains(self.get(), '3 hours ago')

    def test_like_button_shows_whether_you_liked_the_post(self):
        liked = self.make_post('liked one')
        self.make_post('not liked')
        LikePost.objects.create(post=liked, user=self.alice)
        self.assertContains(self.get(), 'aria-pressed="true"', count=1)
        self.assertContains(self.get(), 'aria-pressed="false"', count=1)

    def test_like_buttons_post_to_the_like_endpoint(self):
        post = self.make_post()
        response = self.get()
        self.assertContains(response, 'action="/like-post"')
        self.assertContains(response, f'name="post_id" value="{post.id}"')

    def test_the_active_feed_tab_is_marked(self):
        for_you = r'href="/campus/"\s+aria-current="page"[^>]*>\s*For you'
        following = r'href="/campus/\?feed=following"\s+aria-current="page"[^>]*>\s*Following'

        html = self.get().content.decode()
        self.assertRegex(html, for_you)
        self.assertNotRegex(html, following)

        html = self.get(feed='following').content.decode()
        self.assertRegex(html, following)
        self.assertNotRegex(html, for_you)

    def test_empty_feed_invites_the_user_to_post(self):
        response = self.get()
        self.assertContains(response, 'Nothing here yet')
        self.assertContains(response, 'Be the first to share something')

    def test_empty_following_feed_explains_what_to_do(self):
        self.assertContains(self.get(feed='following'), 'Follow people to see their posts here')

    def test_suggestions_offer_a_follow_button(self):
        response = self.get()
        self.assertContains(response, 'People you may know')
        self.assertContains(response, 'aria-label="Follow bob"')
        self.assertContains(response, 'action="/follow"')

    def test_suggestions_are_hidden_when_nobody_is_left_to_suggest(self):
        FollowersCount.objects.create(follower=self.alice, user=self.bob)
        self.assertNotContains(self.get(), 'People you may know')

    def test_captions_are_escaped(self):
        self.make_post('<script>alert(1)</script>')
        response = self.get()
        self.assertNotContains(response, '<script>alert(1)</script>')
        self.assertContains(response, '&lt;script&gt;alert(1)&lt;/script&gt;')

    def test_authors_without_an_image_get_their_initials(self):
        Profile.objects.filter(user=self.bob).update(profileimg=None)
        self.make_post()
        self.assertRegex(self.get().content.decode(), r'>\s*BO\s*</span>')


class ProfilePageTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        Profile.objects.filter(user=self.bob).update(bio='Photographer <b>always</b>', location='Cape Town')
        self.client.force_login(self.alice)

    def get(self, username='bob'):
        return self.client.get(reverse('profile', kwargs={'pk': username}))

    def make_post(self, user, caption='hi'):
        return Post.objects.create(user=user, image='post_images/test.jpg', caption=caption)

    def test_uses_the_base_layout(self):
        response = self.get()
        self.assertTemplateUsed(response, 'profile.html')
        self.assertTemplateUsed(response, 'base.html')

    def test_shows_the_bio_and_location_escaped(self):
        response = self.get()
        self.assertContains(response, 'Cape Town')
        self.assertContains(response, 'Photographer &lt;b&gt;always&lt;/b&gt;')
        self.assertNotContains(response, '<b>always</b>')

    def test_other_people_get_follow_and_message_buttons(self):
        response = self.get()
        self.assertFalse(response.context['is_own_profile'])
        self.assertContains(response, 'action="/follow"')
        self.assertContains(response, 'name="user" value="bob"')
        self.assertContains(response, f'name="second_person_id" value="{self.bob.id}"')
        self.assertNotContains(response, 'Edit profile')

    def test_your_own_profile_offers_editing_instead(self):
        response = self.get('alice')
        self.assertTrue(response.context['is_own_profile'])
        self.assertContains(response, 'Edit profile')
        self.assertNotContains(response, 'action="/follow"')
        self.assertNotContains(response, 'second_person_id')

    def test_follow_button_reflects_the_current_state(self):
        response = self.get()
        self.assertFalse(response.context['is_following'])
        self.assertContains(response, '>Follow</button>')
        FollowersCount.objects.create(follower=self.alice, user=self.bob)
        response = self.get()
        self.assertTrue(response.context['is_following'])
        self.assertContains(response, '>Unfollow</button>')

    def test_stats_show_posts_followers_and_following(self):
        carol = make_user('carol')
        self.make_post(self.bob)
        self.make_post(self.bob)
        FollowersCount.objects.create(follower=self.alice, user=self.bob)
        FollowersCount.objects.create(follower=carol, user=self.bob)
        FollowersCount.objects.create(follower=self.bob, user=carol)
        response = self.get()
        self.assertContains(response, '<b>2</b> posts')
        self.assertContains(response, '<b>2</b> followers')
        self.assertContains(response, '<b>1</b> following')

    def test_posts_are_listed_newest_first(self):
        old = self.make_post(self.bob, 'older')
        self.make_post(self.bob, 'newer')
        Post.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=1))
        captions = [post.caption for post in self.get().context['user_posts']]
        self.assertEqual(captions, ['newer', 'older'])

    def test_empty_states_differ_for_your_own_profile(self):
        self.assertContains(self.get(), 'No posts yet')
        self.assertContains(self.get('alice'), 'You haven’t shared anything yet')


class NextRedirectTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.post = Post.objects.create(user=self.bob, image='post_images/test.jpg', caption='hi')
        self.client.force_login(self.alice)

    def test_liking_returns_to_a_safe_next_url(self):
        response = self.client.post(
            reverse('like-post'), {'post_id': self.post.id, 'next': '/campus/?feed=following'}
        )
        self.assertRedirects(response, '/campus/?feed=following', fetch_redirect_response=False)

    def test_liking_ignores_external_next_urls(self):
        for target in ('https://evil.example/', '//evil.example/', 'javascript:alert(1)'):
            with self.subTest(target=target):
                response = self.client.post(
                    reverse('like-post'), {'post_id': self.post.id, 'next': target}
                )
                self.assertRedirects(response, '/campus/', fetch_redirect_response=False)

    def test_following_returns_to_a_safe_next_url(self):
        response = self.client.post(reverse('follow'), {'user': 'bob', 'next': '/campus/?feed=following'})
        self.assertRedirects(response, '/campus/?feed=following', fetch_redirect_response=False)

    def test_following_ignores_external_next_urls(self):
        response = self.client.post(reverse('follow'), {'user': 'bob', 'next': 'https://evil.example/'})
        self.assertRedirects(
            response, reverse('profile', kwargs={'pk': 'bob'}), fetch_redirect_response=False
        )

    def test_home_forms_carry_the_current_page_as_next(self):
        make_user('carol')
        FollowersCount.objects.create(follower=self.alice, user=self.bob)
        response = self.client.get('/campus/', {'feed': 'following'})
        self.assertContains(response, f'name="next" value="/campus/?feed=following#post-{self.post.id}"')
        self.assertContains(response, 'name="next" value="/campus/?feed=following"')


class SettingsPageTests(TestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        self.enterContext(override_settings(MEDIA_ROOT=media.name))
        self.alice = make_user('alice')
        Profile.objects.filter(user=self.alice).update(bio='Old bio', location='Durban')
        self.client.force_login(self.alice)
        self.url = reverse('settings')

    def profile(self):
        return Profile.objects.get(user=self.alice)

    def post(self, **data):
        return self.client.post(self.url, {'bio': 'x', 'location': 'y', **data})

    def test_page_uses_the_base_layout_and_prefills_the_form(self):
        response = self.client.get(self.url)
        self.assertTemplateUsed(response, 'settings.html')
        self.assertTemplateUsed(response, 'base.html')
        self.assertContains(response, 'Old bio')
        self.assertContains(response, 'value="Durban"')
        self.assertContains(response, 'enctype="multipart/form-data"')

    def test_saving_updates_the_profile_and_confirms(self):
        response = self.post(bio='New bio', location='Cape Town')
        self.assertRedirects(response, self.url, fetch_redirect_response=False)
        self.assertEqual((self.profile().bio, self.profile().location), ('New bio', 'Cape Town'))
        texts = [str(m) for m in get_messages(response.wsgi_request)]
        self.assertIn('Your profile has been updated.', texts)

    def test_a_new_photo_replaces_the_old_one(self):
        self.post(profileimg=image_file('me.png'))
        self.assertIn('me', self.profile().profileimg.name)

    def test_saving_without_a_photo_keeps_the_current_one(self):
        before = self.profile().profileimg.name
        self.post()
        self.assertEqual(self.profile().profileimg.name, before)

    def test_non_image_uploads_are_rejected(self):
        evil = SimpleUploadedFile('evil.html', b'<script>alert(1)</script>', content_type='text/html')
        response = self.post(profileimg=evil)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'role="alert"')
        self.assertEqual(self.profile().bio, 'Old bio')

    def test_oversized_uploads_are_rejected(self):
        big = SimpleUploadedFile('big.png', b'0' * (5 * 1024 * 1024 + 1), content_type='image/png')
        response = self.post(profileimg=big)
        self.assertContains(response, 'Images must be 5 MB or smaller.')
        self.assertEqual(self.profile().bio, 'Old bio')

    def test_overlong_bios_are_rejected(self):
        response = self.post(bio='x' * 501)
        self.assertContains(response, 'role="alert"')
        self.assertEqual(self.profile().bio, 'Old bio')

    def test_missing_fields_no_longer_crash(self):
        self.assertEqual(self.client.post(self.url, {}).status_code, 302)
