import itertools
from datetime import timedelta

from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from main.tests import make_user
from news.models import Article, hash_url
from news.topics import ensure_topics

_numbers = itertools.count(1)


def make_article(**overrides):
    number = next(_numbers)
    values = {
        'source': 'devto',
        'external_id': str(number),
        'title': f'Article {number}',
        'url': f'https://example.com/a/{number}',
        'published_at': timezone.now(),
        **overrides,
    }
    values.setdefault('url_hash', hash_url(values['url']))
    slugs = values.pop('topics', ())
    article = Article.objects.create(**values)
    if slugs:
        found = ensure_topics()
        article.topics.set([found[slug] for slug in slugs])
    return article


class HomeTestCase(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.client.force_login(self.alice)

    def get(self, **params):
        return self.client.get('/', params)

    def titles(self, response):
        return [article.title for article in response.context['page']]


class HomeFeedTests(HomeTestCase):
    def test_the_home_address_is_the_news_feed(self):
        self.assertEqual(reverse('index'), '/')
        response = self.get()
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'news/home.html')
        self.assertTemplateUsed(response, 'base.html')

    def test_it_needs_a_signed_in_user(self):
        self.client.logout()
        response = self.get()
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login-or-register', response['Location'])

    def test_it_greets_the_user_by_name(self):
        self.assertContains(self.get(), 'Good to see you, alice')

    def test_the_sidebar_marks_home_as_current(self):
        self.assertRegex(self.get().content.decode(), r'href="/"\s+aria-current="page"')

    def test_articles_are_listed_newest_first_and_hidden_ones_are_left_out(self):
        now = timezone.now()
        make_article(title='Oldest', published_at=now - timedelta(days=2))
        make_article(title='Newest', published_at=now)
        make_article(title='Middle', published_at=now - timedelta(days=1))
        make_article(title='Hidden one', published_at=now, hidden=True)
        response = self.get()
        self.assertEqual(self.titles(response), ['Newest', 'Middle', 'Oldest'])
        self.assertNotContains(response, 'Hidden one')


class ArticleCardTests(HomeTestCase):
    def test_the_title_links_out_to_the_source_safely(self):
        make_article(title='Learning Django', url='https://example.com/learning-django')
        response = self.get()
        self.assertContains(response, 'href="https://example.com/learning-django"')
        self.assertContains(response, 'target="_blank"')
        self.assertContains(response, 'rel="noopener noreferrer"')

    def test_the_card_names_the_source_and_how_long_ago_it_was_published(self):
        make_article(source='hackernews', published_at=timezone.now() - timedelta(hours=3, minutes=10))
        response = self.get()
        self.assertContains(response, 'Hacker News')
        self.assertContains(response, '3 hours ago')

    def test_the_author_and_summary_are_shown_when_there_are_some(self):
        make_article(author='Dev J. Shah', summary='A short summary of the piece.')
        response = self.get()
        self.assertContains(response, 'Dev J. Shah')
        self.assertContains(response, 'A short summary of the piece.')

    def test_a_card_without_a_summary_author_or_image_still_works(self):
        make_article(title='Bare article', summary='', author='', image_url='')
        response = self.get()
        self.assertContains(response, 'Bare article')
        self.assertNotContains(response, 'data-article-image')

    def test_text_from_the_source_is_escaped(self):
        make_article(title='<script>alert(1)</script>', summary='<b>bold</b>', author='<i>me</i>')
        response = self.get()
        self.assertNotContains(response, '<script>alert(1)</script>')
        self.assertContains(response, '&lt;script&gt;alert(1)&lt;/script&gt;')
        self.assertNotContains(response, '<b>bold</b>')
        self.assertNotContains(response, '<i>me</i>')

    def test_images_are_shown_lazily_and_without_sending_a_referrer(self):
        make_article(image_url='https://example.com/i.png')
        make_article(image_url='')
        response = self.get()
        self.assertContains(response, 'data-article-image', count=1)
        self.assertContains(response, 'src="https://example.com/i.png"')
        self.assertContains(response, 'referrerpolicy="no-referrer"')
        self.assertContains(response, 'loading="lazy"')

    def test_unsafe_links_and_images_are_never_rendered(self):
        make_article(title='Sketchy', url='javascript:alert(1)', image_url='javascript:alert(2)')
        response = self.get()
        self.assertContains(response, 'Sketchy')
        self.assertNotContains(response, 'javascript:')

    def test_topics_appear_as_links_to_the_topic_filter(self):
        make_article(topics=['python', 'web'])
        response = self.get()
        self.assertContains(response, 'href="/?topic=python"')
        self.assertContains(response, 'href="/?topic=web"')


class TopicFilterTests(HomeTestCase):
    def setUp(self):
        super().setUp()
        make_article(title='A python story', topics=['python'])
        make_article(title='A web story', topics=['web'])
        make_article(title='Both', topics=['python', 'web'])
        make_article(title='No topic')

    def tabs(self, response):
        return [(tab['label'], tab['active']) for tab in response.context['tabs']]

    def test_by_default_every_article_is_shown_under_all(self):
        response = self.get()
        self.assertEqual(sorted(self.titles(response)), ['A python story', 'A web story', 'Both', 'No topic'])
        self.assertEqual(
            self.tabs(response),
            [('All', True), ('Web', False), ('Python', False), ('DevOps', False), ('Databases', False),
             ('Security', False), ('AI', False), ('Career', False)],
        )

    def test_a_topic_shows_only_its_articles(self):
        response = self.get(topic='python')
        self.assertEqual(sorted(self.titles(response)), ['A python story', 'Both'])
        self.assertEqual([label for label, active in self.tabs(response) if active], ['Python'])

    def test_the_tabs_link_to_the_filters(self):
        urls = {tab['label']: tab['url'] for tab in self.get().context['tabs']}
        self.assertEqual(urls['All'], '/')
        self.assertEqual(urls['Web'], '/?topic=web')

    def test_an_unknown_or_blank_topic_falls_back_to_all(self):
        for value in ('mystery', '', 'PYTHON', "python'--"):
            with self.subTest(value=value):
                response = self.get(topic=value)
                self.assertEqual(len(self.titles(response)), 4)
                self.assertEqual([label for label, active in self.tabs(response) if active], ['All'])

    def test_a_topic_with_nothing_in_it_says_so(self):
        response = self.get(topic='career')
        self.assertContains(response, 'Nothing under Career yet')


class PaginationTests(HomeTestCase):
    def setUp(self):
        super().setUp()
        from news.views import PAGE_SIZE
        self.page_size = PAGE_SIZE
        now = timezone.now()
        for number in range(PAGE_SIZE + 5):
            make_article(
                title=f'Story {number:02d}',
                published_at=now - timedelta(minutes=number),
                topics=['python'] if number % 2 == 0 else [],
            )

    def test_a_page_holds_twenty_articles(self):
        self.assertEqual(self.page_size, 20)
        response = self.get()
        self.assertEqual(len(self.titles(response)), 20)
        self.assertEqual(self.titles(response)[0], 'Story 00')

    def test_the_second_page_has_the_rest(self):
        response = self.get(page=2)
        self.assertEqual(self.titles(response), [f'Story {n:02d}' for n in range(20, 25)])

    def test_the_links_between_pages(self):
        first, second = self.get(), self.get(page=2)
        self.assertEqual((first.context['prev_url'], first.context['next_url']), (None, '/?page=2'))
        self.assertEqual((second.context['prev_url'], second.context['next_url']), ('/', None))
        self.assertContains(first, 'href="/?page=2"')

    def test_the_links_keep_the_topic(self):
        first = self.get(topic='python')
        self.assertEqual(len(self.titles(first)), 13)  # 25 stories, every other one is Python
        self.assertEqual(first.context['next_url'], None)
        # Make the topic span two pages to see the links.
        for number in range(30):
            make_article(title=f'Extra {number}', topics=['python'])
        first = self.get(topic='python')
        self.assertEqual(first.context['next_url'], '/?topic=python&page=2')
        second = self.get(topic='python', page=2)
        self.assertEqual(second.context['prev_url'], '/?topic=python')

    def test_bad_page_numbers_are_clamped(self):
        self.assertEqual(self.get(page='x').context['page'].number, 1)
        self.assertEqual(self.get(page=0).context['page'].number, 1)
        self.assertEqual(self.get(page=-3).context['page'].number, 1)
        self.assertEqual(self.get(page=99).context['page'].number, 2)

    def test_a_single_page_shows_no_page_links(self):
        Article.objects.all().delete()
        make_article(title='Only one')
        response = self.get()
        self.assertNotContains(response, 'aria-label="Pages"')


class EmptyAndCostTests(HomeTestCase):
    def test_with_no_articles_the_page_explains_and_still_works(self):
        response = self.get()
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'No articles yet')

    def count_queries(self):
        with CaptureQueriesContext(connection) as context:
            self.assertEqual(self.get().status_code, 200)
        return len(context)

    def test_the_number_of_queries_does_not_grow_with_the_number_of_articles(self):
        for _ in range(3):
            make_article(topics=['python', 'web'])
        few = self.count_queries()
        for _ in range(15):
            make_article(topics=['python', 'ai'])
        self.assertEqual(self.count_queries(), few)


@override_settings(NEWS_PLACEHOLDER_COVERS=True)
class CardLayoutTests(HomeTestCase):
    def test_a_card_without_an_image_gets_a_placeholder_cover(self):
        make_article(source='hackernews', image_url='')
        response = self.get()
        self.assertContains(response, 'data-article-placeholder', count=1)
        self.assertNotContains(response, 'data-article-image')

    def test_a_card_with_an_image_has_no_placeholder(self):
        make_article(image_url='https://example.com/i.png')
        response = self.get()
        self.assertContains(response, 'data-article-image', count=1)
        self.assertNotContains(response, 'data-article-placeholder')

    def test_every_card_has_a_source_badge_with_the_sources_initial(self):
        make_article(source='hackernews')
        make_article(source='lobsters')
        html = self.get().content.decode()
        self.assertEqual(html.count('data-source-badge'), 2)
        self.assertRegex(html, r'data-source-badge[^>]*>\s*H\s*<')
        self.assertRegex(html, r'data-source-badge[^>]*>\s*L\s*<')

    def test_the_article_is_linked_once_per_card(self):
        make_article(url='https://example.com/only-once')
        self.assertContains(self.get(), 'href="https://example.com/only-once"', count=1)


class TopicCountTests(HomeTestCase):
    def test_each_topic_shows_how_many_visible_articles_it_has(self):
        make_article(topics=['python'])
        make_article(topics=['python', 'web'])
        make_article(topics=['web'], hidden=True)
        make_article()
        counts = {tab['label']: tab['count'] for tab in self.get().context['tabs']}
        self.assertEqual(counts['All'], 3)
        self.assertEqual(counts['Python'], 2)
        self.assertEqual(counts['Web'], 1)
        self.assertEqual(counts['Career'], 0)

    def test_the_counts_are_shown_on_the_page(self):
        make_article(topics=['python'])
        self.assertContains(self.get(), 'data-topic-count')


@override_settings(NEWS_PLACEHOLDER_COVERS=False)
class WithoutPlaceholderCoversTests(HomeTestCase):
    """What a finished production site shows: no stand-in covers for articles without an image."""

    def test_a_card_with_no_image_has_no_cover_at_all(self):
        make_article(title='No picture', source='hackernews', image_url='')
        response = self.get()
        self.assertContains(response, 'No picture')
        self.assertNotContains(response, 'data-article-placeholder')
        self.assertNotContains(response, 'data-article-image')

    def test_cards_with_images_are_unaffected(self):
        make_article(image_url='https://example.com/i.png')
        self.assertContains(self.get(), 'data-article-image', count=1)

    def test_the_setting_decides(self):
        make_article(image_url='')
        with override_settings(NEWS_PLACEHOLDER_COVERS=True):
            self.assertContains(self.get(), 'data-article-placeholder', count=1)
        self.assertNotContains(self.get(), 'data-article-placeholder')
