import tempfile

from django.test import TestCase, override_settings
from django.urls import reverse

from main.models import LikePost, Post
from main.tests import image_file, make_user
from points import rules
from points.models import XPAward
from points.services import total_xp


class PostXPTests(TestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        self.enterContext(override_settings(MEDIA_ROOT=media.name))
        self.alice = make_user('alice')
        self.client.force_login(self.alice)

    def upload(self):
        return self.client.post(reverse('upload'), {'image_upload': image_file(), 'caption': 'hi'})

    def test_a_new_post_earns_xp(self):
        rule = rules.RULES[rules.POST_CREATED]
        self.upload()
        post = Post.objects.get()
        award = XPAward.objects.get()
        self.assertEqual(
            (award.user, award.reason, award.amount, award.key),
            (self.alice, rules.POST_CREATED, rule.amount, f'post:{post.pk}'),
        )

    def test_a_rejected_upload_earns_nothing(self):
        self.client.post(reverse('upload'), {'caption': 'no image'})
        self.assertEqual(Post.objects.count(), 0)
        self.assertEqual(XPAward.objects.count(), 0)

    def test_posting_stops_earning_at_the_daily_cap(self):
        rule = rules.RULES[rules.POST_CREATED]
        for _ in range(rule.daily_cap + 1):
            self.upload()
        self.assertEqual(Post.objects.count(), rule.daily_cap + 1)
        self.assertEqual(total_xp(self.alice), rule.daily_cap * rule.amount)


class LikeXPTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.post = Post.objects.create(user=self.bob, image='post_images/test.jpg', caption='hi')
        self.client.force_login(self.alice)

    def like(self, user=None):
        if user is not None:
            self.client.force_login(user)
        return self.client.post(reverse('like-post'), {'post_id': self.post.id})

    def test_a_like_earns_the_author_xp_and_not_the_liker(self):
        rule = rules.RULES[rules.LIKE_RECEIVED]
        self.like()
        award = XPAward.objects.get()
        self.assertEqual(
            (award.user, award.reason, award.amount, award.key),
            (self.bob, rules.LIKE_RECEIVED, rule.amount, f'like:{self.post.pk}:{self.alice.pk}'),
        )
        self.assertEqual(total_xp(self.alice), 0)

    def test_liking_your_own_post_earns_nothing(self):
        self.like(self.bob)
        self.assertTrue(LikePost.objects.filter(post=self.post, user=self.bob).exists())
        self.assertEqual(XPAward.objects.count(), 0)

    def test_unliking_keeps_the_xp_and_liking_again_does_not_earn_it_twice(self):
        rule = rules.RULES[rules.LIKE_RECEIVED]
        self.like()
        self.like()  # unlike
        self.assertEqual(total_xp(self.bob), rule.amount)
        self.like()  # like again
        self.assertTrue(LikePost.objects.filter(post=self.post, user=self.alice).exists())
        self.assertEqual(total_xp(self.bob), rule.amount)

    def test_each_different_person_who_likes_earns_the_author_xp(self):
        rule = rules.RULES[rules.LIKE_RECEIVED]
        self.like()
        self.like(make_user('carol'))
        self.assertEqual(total_xp(self.bob), 2 * rule.amount)

    def test_likes_stop_earning_at_the_daily_cap(self):
        rule = rules.RULES[rules.LIKE_RECEIVED]
        for number in range(rule.daily_cap + 1):
            self.like(make_user(f'fan{number}'))
        self.assertEqual(LikePost.objects.count(), rule.daily_cap + 1)
        self.assertEqual(total_xp(self.bob), rule.daily_cap * rule.amount)
