from django.test import SimpleTestCase

from news.demo import DEMO_ARTICLES, DEMO_SAVES, DEMO_VOTES

SLUGS = {article[0] for article in DEMO_ARTICLES}
DEMO_USERNAMES = {'ada', 'kofi', 'thandi', 'miguel'}


class DemoEngagementDataTests(SimpleTestCase):
    def test_votes_refer_to_real_demo_articles_and_users(self):
        for slug, by_direction in DEMO_VOTES.items():
            with self.subTest(slug=slug):
                self.assertIn(slug, SLUGS)
                self.assertTrue(set(by_direction) <= {'up', 'down'})
                for usernames in by_direction.values():
                    self.assertTrue(set(usernames) <= DEMO_USERNAMES)

    def test_nobody_votes_both_ways_on_the_same_article(self):
        for slug, by_direction in DEMO_VOTES.items():
            with self.subTest(slug=slug):
                up, down = set(by_direction.get('up', ())), set(by_direction.get('down', ()))
                self.assertFalse(up & down)

    def test_saves_refer_to_real_demo_articles_and_users(self):
        for username, slugs in DEMO_SAVES.items():
            with self.subTest(username=username):
                self.assertIn(username, DEMO_USERNAMES)
                self.assertTrue(set(slugs) <= SLUGS)
                self.assertEqual(len(set(slugs)), len(slugs))

    def test_there_is_both_praise_and_a_downvote_to_show(self):
        directions = {direction for by_direction in DEMO_VOTES.values() for direction in by_direction}
        self.assertEqual(directions, {'up', 'down'})
