from datetime import timedelta

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from chat.models import ChatMessage, Thread
from chat.tests import make_user


class MessagesPageTests(TestCase):
    def setUp(self):
        self.alice, self.bob, self.carol = make_user('alice'), make_user('bob'), make_user('carol')
        self.with_bob = Thread.objects.create(first_person=self.alice, second_person=self.bob)
        self.with_carol = Thread.objects.create(first_person=self.carol, second_person=self.alice)
        self.others = Thread.objects.create(first_person=self.bob, second_person=self.carol)
        self.client.force_login(self.alice)
        self.url = reverse('messages')

    def say(self, thread, user, text, minutes_ago=0):
        message = ChatMessage.objects.create(thread=thread, user=user, message=text)
        ChatMessage.objects.filter(pk=message.pk).update(
            timestamp=timezone.now() - timedelta(minutes=minutes_ago)
        )
        return message

    def usernames(self, response):
        return [c['other'].username for c in response.context['conversations']]

    def test_uses_the_base_layout(self):
        response = self.client.get(self.url)
        self.assertTemplateUsed(response, 'messages.html')
        self.assertTemplateUsed(response, 'base.html')

    def test_lists_the_other_person_of_each_of_my_conversations_only(self):
        self.assertEqual(sorted(self.usernames(self.client.get(self.url))), ['bob', 'carol'])

    def test_conversations_are_ordered_by_their_latest_message(self):
        self.say(self.with_bob, self.bob, 'old', minutes_ago=30)
        self.assertEqual(self.usernames(self.client.get(self.url)), ['bob', 'carol'])  # carol has none
        self.say(self.with_carol, self.carol, 'new', minutes_ago=1)
        self.assertEqual(self.usernames(self.client.get(self.url)), ['carol', 'bob'])
        self.say(self.with_bob, self.alice, 'newest')
        self.assertEqual(self.usernames(self.client.get(self.url)), ['bob', 'carol'])

    def test_the_latest_conversation_is_open_by_default(self):
        self.say(self.with_bob, self.bob, 'hi', minutes_ago=5)
        self.say(self.with_carol, self.carol, 'yo', minutes_ago=1)
        response = self.client.get(self.url)
        self.assertEqual(response.context['active']['thread'], self.with_carol)
        self.assertFalse(response.context['thread_requested'])

    def test_a_requested_conversation_is_opened(self):
        response = self.client.get(self.url, {'thread': self.with_bob.id})
        self.assertEqual(response.context['active']['thread'], self.with_bob)
        self.assertTrue(response.context['thread_requested'])

    def test_unusable_thread_requests_fall_back_to_the_default(self):
        for value in ('abc', '99999', str(self.others.id), '', '-1'):
            with self.subTest(value=value):
                response = self.client.get(self.url, {'thread': value})
                self.assertFalse(response.context['thread_requested'])
                self.assertNotEqual(response.context['active']['thread'], self.others)

    def test_shows_only_the_open_conversations_messages_oldest_first_and_escaped(self):
        first = self.say(self.with_bob, self.alice, 'first <b>bold</b>', minutes_ago=10)
        self.say(self.with_bob, self.bob, 'second', minutes_ago=5)
        elsewhere = self.say(self.with_carol, self.carol, 'other chat', minutes_ago=1)
        response = self.client.get(self.url, {'thread': self.with_bob.id})
        self.assertEqual([m.message for m in response.context['chat_messages']], ['first <b>bold</b>', 'second'])
        self.assertContains(response, 'first &lt;b&gt;bold&lt;/b&gt;')
        self.assertNotContains(response, '<b>bold</b>')
        self.assertContains(response, f'data-message-id="{first.id}"')
        self.assertNotContains(response, f'data-message-id="{elsewhere.id}"')

    def test_only_the_latest_messages_are_loaded(self):
        ChatMessage.objects.bulk_create(
            [ChatMessage(thread=self.with_bob, user=self.bob, message=f'm{i}') for i in range(105)]
        )
        messages = self.client.get(self.url, {'thread': self.with_bob.id}).context['chat_messages']
        self.assertEqual(len(messages), 100)
        self.assertEqual((messages[0].message, messages[-1].message), ('m5', 'm104'))

    def test_previews_show_the_latest_message_and_whether_it_was_mine(self):
        self.say(self.with_bob, self.alice, 'see you', minutes_ago=3)
        self.say(self.with_carol, self.carol, 'hello there', minutes_ago=1)
        response = self.client.get(self.url)
        self.assertContains(response, 'You: see you')
        self.assertContains(response, 'hello there')
        self.assertNotContains(response, 'You: hello there')

    def test_the_page_carries_what_the_script_needs(self):
        response = self.client.get(self.url, {'thread': self.with_bob.id})
        self.assertContains(response, f'data-user-id="{self.alice.id}"')
        self.assertContains(response, f'data-active-thread="{self.with_bob.id}"')
        self.assertContains(response, 'data-socket-path="/chat/messages/"')
        self.assertContains(response, 'id="message-template"')
        self.assertContains(response, 'js/messages.js')

    def test_a_user_without_conversations_sees_how_to_start_one(self):
        self.client.force_login(make_user('dana'))
        response = self.client.get(self.url)
        self.assertContains(response, 'No conversations yet')
        self.assertIsNone(response.context['active'])
        self.assertNotContains(response, 'data-message-form')

    def test_the_query_count_does_not_grow_with_the_number_of_conversations(self):
        def count():
            with CaptureQueriesContext(connection) as queries:
                self.assertEqual(self.client.get(self.url).status_code, 200)
            return len(queries)

        self.say(self.with_bob, self.bob, 'hi')
        few = count()
        for i in range(6):
            friend = make_user(f'friend{i}')
            thread = Thread.objects.create(first_person=self.alice, second_person=friend)
            self.say(thread, friend, 'hello')
        self.assertEqual(count(), few)


class StartConversationTests(TestCase):
    def setUp(self):
        self.alice, self.bob = make_user('alice'), make_user('bob')
        self.client.force_login(self.alice)

    def start(self):
        return self.client.post(reverse('create_thread_api'), {'second_person_id': self.bob.id})

    def test_messaging_someone_opens_that_conversation(self):
        response = self.start()
        thread = Thread.objects.get()
        self.assertRedirects(
            response, f"{reverse('messages')}?thread={thread.id}", fetch_redirect_response=False
        )

    def test_messaging_someone_again_opens_the_existing_conversation(self):
        self.start()
        thread = Thread.objects.get()
        self.assertRedirects(
            self.start(), f"{reverse('messages')}?thread={thread.id}", fetch_redirect_response=False
        )
        self.assertEqual(Thread.objects.count(), 1)

    def test_a_conversation_started_by_the_other_person_is_reused(self):
        thread = Thread.objects.create(first_person=self.bob, second_person=self.alice)
        self.assertRedirects(
            self.start(), f"{reverse('messages')}?thread={thread.id}", fetch_redirect_response=False
        )
        self.assertEqual(Thread.objects.count(), 1)
