from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from news.models import ArticleVote, Bookmark
from news.test_home import HomeTestCase, make_article

UP, DOWN = ArticleVote.UP, ArticleVote.DOWN


class CardActionTests(HomeTestCase):
    def html(self, **params):
        return self.get(**params).content.decode()

    def test_every_card_has_an_anchor_to_return_to(self):
        article = make_article()
        self.assertContains(self.get(), f'id="article-{article.pk}"')

    def test_the_vote_and_save_forms_post_to_their_endpoints(self):
        article = make_article()
        response = self.get()
        self.assertContains(response, f'action="/news/{article.pk}/vote" method="post"', count=1)
        self.assertContains(response, f'action="/news/{article.pk}/save" method="post"', count=1)

    def test_the_forms_carry_a_csrf_token(self):
        article = make_article()
        html = self.html()
        for action in ('vote', 'save'):
            with self.subTest(action=action):
                self.assertRegex(
                    html,
                    rf'action="/news/{article.pk}/{action}" method="post"[^>]*>\s*<input type="hidden" name="csrfmiddlewaretoken"',
                )

    def test_the_forms_return_to_the_same_card_on_the_same_page(self):
        article = make_article(topics=['python'])
        self.assertContains(
            self.get(topic='python'), f'name="next" value="/?topic=python#article-{article.pk}"', count=2,
        )

    def test_a_card_you_have_not_voted_on_has_no_button_pressed(self):
        make_article()
        html = self.html()
        self.assertIn('value="up" aria-pressed="false"', html)
        self.assertIn('value="down" aria-pressed="false"', html)

    def test_the_buttons_show_your_own_vote(self):
        article = make_article()
        vote = ArticleVote.objects.create(user=self.alice, article=article, value=UP)
        html = self.html()
        self.assertIn('value="up" aria-pressed="true"', html)
        self.assertIn('value="down" aria-pressed="false"', html)
        vote.value = DOWN
        vote.save()
        html = self.html()
        self.assertIn('value="up" aria-pressed="false"', html)
        self.assertIn('value="down" aria-pressed="true"', html)

    def test_other_peoples_votes_and_saves_do_not_show_as_yours(self):
        from main.tests import make_user
        article = make_article()
        bob = make_user('bob')
        ArticleVote.objects.create(user=bob, article=article, value=UP)
        Bookmark.objects.create(user=bob, article=article)
        html = self.html()
        self.assertIn('value="up" aria-pressed="false"', html)
        self.assertRegex(html, r'data-save-button aria-pressed="false"')

    def test_the_upvote_count_appears_only_when_there_are_upvotes(self):
        make_article(upvotes=7)
        self.assertRegex(self.html(), r'data-vote-count>\s*7\s*<')
        make_article(upvotes=0)
        self.assertEqual(self.html().count('data-vote-count'), 1)

    def test_the_buttons_have_names_for_screen_readers(self):
        make_article()
        html = self.html()
        self.assertIn('aria-label="Upvote"', html)
        self.assertIn('aria-label="Downvote"', html)
        self.assertIn('aria-label="Save for later"', html)

    def test_the_save_button_reflects_whether_you_saved_it(self):
        article = make_article()
        html = self.html()
        self.assertIn('data-save-button aria-pressed="false" aria-label="Save for later"', html)
        Bookmark.objects.create(user=self.alice, article=article)
        html = self.html()
        self.assertIn('data-save-button aria-pressed="true" aria-label="Remove from saved"', html)

    def test_articles_carry_your_vote_and_save_for_the_template(self):
        voted, saved, plain = make_article(), make_article(), make_article()
        ArticleVote.objects.create(user=self.alice, article=voted, value=DOWN)
        Bookmark.objects.create(user=self.alice, article=saved)
        flags = {a.pk: (a.my_vote, a.saved) for a in self.get().context['page']}
        self.assertEqual(flags, {voted.pk: (DOWN, False), saved.pk: (0, True), plain.pk: (0, False)})

    def count_queries(self):
        with CaptureQueriesContext(connection) as context:
            self.assertEqual(self.get().status_code, 200)
        return len(context)

    def test_the_number_of_queries_does_not_grow_with_the_number_of_cards(self):
        for article in [make_article(topics=['python']) for _ in range(3)]:
            ArticleVote.objects.create(user=self.alice, article=article, value=UP)
            Bookmark.objects.create(user=self.alice, article=article)
        few = self.count_queries()
        for article in [make_article(topics=['ai']) for _ in range(15)]:
            ArticleVote.objects.create(user=self.alice, article=article, value=DOWN)
            Bookmark.objects.create(user=self.alice, article=article)
        self.assertEqual(self.count_queries(), few)


class SavedPageActionTests(HomeTestCase):
    def test_saved_cards_show_as_saved_and_keep_your_vote(self):
        article = make_article(upvotes=1)
        Bookmark.objects.create(user=self.alice, article=article, created_at=timezone.now())
        ArticleVote.objects.create(user=self.alice, article=article, value=UP)
        html = self.client.get('/saved/').content.decode()
        self.assertIn('data-save-button aria-pressed="true" aria-label="Remove from saved"', html)
        self.assertIn('value="up" aria-pressed="true"', html)
        self.assertIn(f'name="next" value="/saved/#article-{article.pk}"', html)
