from datetime import timedelta
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.utils import timezone

from main.tests import make_user
from news import ranking, views, votes
from news.models import ArticleVote
from news.test_home import HomeTestCase, make_article


class HotScoreTests(SimpleTestCase):
    def test_a_known_value(self):
        self.assertAlmostEqual(ranking.hot_score(3, 2), 0.5)  # (3 + 1) / (2 + 2) ** 1.5

    def test_more_votes_rank_higher_at_the_same_age(self):
        self.assertGreater(ranking.hot_score(5, 10), ranking.hot_score(2, 10))

    def test_newer_ranks_higher_with_the_same_votes(self):
        self.assertGreater(ranking.hot_score(2, 1), ranking.hot_score(2, 5))

    def test_an_unvoted_article_is_worth_something_and_fades(self):
        self.assertGreater(ranking.hot_score(0, 0), ranking.hot_score(0, 24))
        self.assertGreater(ranking.hot_score(0, 24), 0)

    def test_down_voted_articles_sink_below_unvoted_ones(self):
        self.assertEqual(ranking.hot_score(-1, 5), 0)
        self.assertLess(ranking.hot_score(-3, 1), 0)
        self.assertLess(ranking.hot_score(-1, 1), ranking.hot_score(0, 500))

    def test_a_well_voted_older_article_can_beat_a_new_unvoted_one_but_not_a_lightly_voted_one(self):
        self.assertGreater(ranking.hot_score(30, 20), ranking.hot_score(0, 1))
        self.assertLess(ranking.hot_score(10, 20), ranking.hot_score(0, 1))

    def test_a_negative_age_counts_as_zero(self):
        self.assertEqual(ranking.hot_score(1, -5), ranking.hot_score(1, 0))


class RankArticlesTests(SimpleTestCase):
    NOW = timezone.now()

    def article(self, pk, score, hours_ago):
        return SimpleNamespace(pk=pk, score=score, published_at=self.NOW - timedelta(hours=hours_ago))

    def pks(self, articles):
        return [article.pk for article in articles]

    def test_it_orders_by_hot_score_highest_first(self):
        fresh, popular, stale = self.article(1, 0, 1), self.article(2, 30, 20), self.article(3, 0, 40)
        ranked = ranking.rank_articles([stale, fresh, popular], now=self.NOW)
        self.assertEqual(self.pks(ranked), [2, 1, 3])

    def test_ties_go_to_the_newer_article_and_then_the_higher_id(self):
        same_time = [self.article(1, 0, 5), self.article(2, 0, 5)]
        self.assertEqual(self.pks(ranking.rank_articles(same_time, now=self.NOW)), [2, 1])
        older, newer = self.article(1, 0, 9), self.article(2, 0, 3)
        # The same score and age would tie; here the newer one also wins on score.
        self.assertEqual(self.pks(ranking.rank_articles([older, newer], now=self.NOW)), [2, 1])

    def test_it_returns_a_new_list_and_handles_nothing(self):
        articles = [self.article(1, 0, 5), self.article(2, 9, 5)]
        ranked = ranking.rank_articles(articles, now=self.NOW)
        self.assertEqual(self.pks(articles), [1, 2])
        self.assertEqual(self.pks(ranked), [2, 1])
        self.assertEqual(ranking.rank_articles([], now=self.NOW), [])

    def test_without_a_given_time_it_uses_now(self):
        self.assertEqual(self.pks(ranking.rank_articles([self.article(1, 0, 5)])), [1])


class HomeSortTests(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.now = timezone.now()

    def two_articles(self):
        make_article(title='Fresh', published_at=self.now - timedelta(hours=1))
        make_article(title='Popular', published_at=self.now - timedelta(hours=20), upvotes=30)

    def sorts(self, response):
        return [(sort['label'], sort['url'], sort['active']) for sort in response.context['sorts']]

    def test_hot_is_the_default_and_lifts_well_voted_articles(self):
        self.two_articles()
        response = self.get()
        self.assertEqual(self.titles(response), ['Popular', 'Fresh'])
        self.assertEqual(response.context['sort'], 'hot')

    def test_new_is_strictly_newest_first_whatever_the_votes(self):
        self.two_articles()
        response = self.get(sort='new')
        self.assertEqual(self.titles(response), ['Fresh', 'Popular'])
        self.assertEqual(response.context['sort'], 'new')

    def test_an_unknown_sort_falls_back_to_hot(self):
        self.two_articles()
        for value in ('top', '', 'HOT', "new'--"):
            with self.subTest(value=value):
                response = self.get(sort=value)
                self.assertEqual(response.context['sort'], 'hot')
                self.assertEqual(self.titles(response), ['Popular', 'Fresh'])

    def test_down_voted_articles_sink_even_when_they_are_the_newest(self):
        make_article(title='Plain', published_at=self.now - timedelta(hours=30))
        make_article(title='Disliked', published_at=self.now, downvotes=4)
        self.assertEqual(self.titles(self.get()), ['Plain', 'Disliked'])

    def test_hidden_articles_are_left_out_of_both_sorts(self):
        make_article(title='Shown')
        make_article(title='Hidden', hidden=True, upvotes=500)
        for sort in ('hot', 'new'):
            with self.subTest(sort=sort):
                self.assertEqual(self.titles(self.get(sort=sort)), ['Shown'])

    def test_the_sort_tabs_say_which_is_active_and_keep_the_topic(self):
        self.assertEqual(self.sorts(self.get()), [('Hot', '/', True), ('New', '/?sort=new', False)])
        self.assertEqual(self.sorts(self.get(sort='new')), [('Hot', '/', False), ('New', '/?sort=new', True)])
        self.assertEqual(
            self.sorts(self.get(topic='python')),
            [('Hot', '/?topic=python', True), ('New', '/?topic=python&sort=new', False)],
        )

    def test_the_topic_tabs_keep_the_sort(self):
        urls = {tab['label']: tab['url'] for tab in self.get(sort='new').context['tabs']}
        self.assertEqual(urls['All'], '/?sort=new')
        self.assertEqual(urls['Python'], '/?topic=python&sort=new')
        hot_urls = {tab['label']: tab['url'] for tab in self.get().context['tabs']}
        self.assertEqual((hot_urls['All'], hot_urls['Python']), ('/', '/?topic=python'))

    def test_the_page_links_keep_the_sort(self):
        for number in range(views.PAGE_SIZE + 5):
            make_article(published_at=self.now - timedelta(minutes=number))
        self.assertEqual(self.get().context['next_url'], '/?page=2')
        self.assertEqual(self.get(sort='new').context['next_url'], '/?sort=new&page=2')
        second = self.get(sort='new', page=2)
        self.assertEqual(second.context['prev_url'], '/?sort=new')
        self.assertEqual(self.get(topic='python', sort='new').context['sort'], 'new')

    def test_hot_ranks_only_the_newest_articles(self):
        for number in range(8):
            make_article(title=f'Story {number}', published_at=self.now - timedelta(hours=number))
        make_article(title='Ancient hit', published_at=self.now - timedelta(days=60), upvotes=1000)
        with mock.patch.object(views, 'RANK_CANDIDATES', 5):
            hot_titles = self.titles(self.get())
            new_titles = self.titles(self.get(sort='new'))
        self.assertEqual(len(hot_titles), 5)
        self.assertNotIn('Ancient hit', hot_titles)
        self.assertIn('Ancient hit', new_titles)

    def test_votes_made_on_the_site_change_the_order(self):
        make_article(title='Newer', published_at=self.now - timedelta(hours=1))
        older = make_article(title='Older', published_at=self.now - timedelta(hours=6))
        self.assertEqual(self.titles(self.get()), ['Newer', 'Older'])
        for number in range(4):
            votes.cast_vote(make_user(f'fan{number}'), older, ArticleVote.UP)
        self.assertEqual(self.titles(self.get()), ['Older', 'Newer'])

    def test_the_page_shows_the_sort_control(self):
        self.assertContains(self.get(), 'aria-label="Sort"')
