from channels.db import database_sync_to_async
from channels.routing import URLRouter
from channels.testing import WebsocketCommunicator
from django.contrib.auth.models import AnonymousUser, User
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from chat import routing
from chat.models import ChatMessage, Thread
from main.models import Profile

application = URLRouter(routing.websocket_urlpatterns)


def make_user(username):
    user = User.objects.create_user(username=username, password='pass12345!')
    Profile.objects.create(user=user, id_user=user.id)
    return user


def socket_for(user):
    communicator = WebsocketCommunicator(application, '/chat/messages/')
    communicator.scope['user'] = user
    return communicator


class ChatConsumerTests(TransactionTestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.mallory = make_user('mallory')
        self.thread = Thread.objects.create(first_person=self.alice, second_person=self.bob)

    async def message_count(self):
        return await database_sync_to_async(ChatMessage.objects.count)()

    async def test_anonymous_user_is_rejected(self):
        communicator = socket_for(AnonymousUser())
        connected, _ = await communicator.connect()
        self.assertFalse(connected)

    async def test_message_is_saved_and_delivered_to_both_participants(self):
        alice_ws, bob_ws = socket_for(self.alice), socket_for(self.bob)
        await alice_ws.connect()
        await bob_ws.connect()

        await alice_ws.send_json_to({'message': 'hello', 'thread_id': self.thread.id})

        for ws in (alice_ws, bob_ws):
            data = await ws.receive_json_from()
            self.assertEqual(data['message'], 'hello')
            self.assertEqual(data['sent_by'], self.alice.id)
            self.assertEqual(data['thread_id'], self.thread.id)
        self.assertEqual(await self.message_count(), 1)

        await alice_ws.disconnect()
        await bob_ws.disconnect()

    async def test_client_cannot_spoof_sender_or_recipient(self):
        alice_ws, bob_ws, mallory_ws = (
            socket_for(self.alice), socket_for(self.bob), socket_for(self.mallory)
        )
        for ws in (alice_ws, bob_ws, mallory_ws):
            await ws.connect()

        await alice_ws.send_json_to({
            'message': 'hi',
            'thread_id': self.thread.id,
            'sent_by': self.bob.id,
            'send_to': self.mallory.id,
        })

        data = await bob_ws.receive_json_from()
        self.assertEqual(data['sent_by'], self.alice.id)
        saved = await database_sync_to_async(ChatMessage.objects.get)()
        self.assertEqual(saved.user_id, self.alice.id)
        self.assertTrue(await mallory_ws.receive_nothing())

        for ws in (alice_ws, bob_ws, mallory_ws):
            await ws.disconnect()

    async def test_non_participant_cannot_post_to_a_thread(self):
        mallory_ws = socket_for(self.mallory)
        await mallory_ws.connect()
        await mallory_ws.send_json_to({'message': 'let me in', 'thread_id': self.thread.id})
        self.assertTrue(await mallory_ws.receive_nothing())
        self.assertEqual(await self.message_count(), 0)
        await mallory_ws.disconnect()

    async def test_invalid_input_is_ignored(self):
        alice_ws = socket_for(self.alice)
        await alice_ws.connect()

        await alice_ws.send_to(text_data='not json at all')
        await alice_ws.send_json_to({'message': 'x', 'thread_id': 'abc'})
        await alice_ws.send_json_to({'message': '   ', 'thread_id': self.thread.id})
        await alice_ws.send_json_to({'message': 'x' * 5000, 'thread_id': self.thread.id})

        self.assertTrue(await alice_ws.receive_nothing())
        self.assertEqual(await self.message_count(), 0)
        await alice_ws.disconnect()


class ChatPageAuthTests(TestCase):
    def test_messages_page_redirects_anonymous_users_to_login(self):
        url = reverse('messages')
        response = self.client.get(url)
        self.assertRedirects(
            response,
            f"{reverse('login_or_register')}?next={url}",
            fetch_redirect_response=False,
        )


class ThreadViewTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.client.force_login(self.alice)
        self.url = reverse('create_thread_api')

    def post(self, user_id):
        return self.client.post(self.url, {'second_person_id': user_id})

    def test_get_is_not_allowed(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_creates_thread_and_redirects_to_messages(self):
        response = self.post(self.bob.id)
        self.assertRedirects(response, reverse('messages'), fetch_redirect_response=False)
        self.assertEqual(Thread.objects.count(), 1)

    def test_does_not_duplicate_a_thread_in_either_direction(self):
        self.post(self.bob.id)
        self.post(self.bob.id)
        self.client.force_login(self.bob)
        self.post(self.alice.id)
        self.assertEqual(Thread.objects.count(), 1)

    def test_rejects_self_unknown_and_malformed_targets(self):
        for target in (self.alice.id, 9999, 'abc', ''):
            with self.subTest(target=target):
                self.post(target)
        self.assertEqual(Thread.objects.count(), 0)

    def test_anonymous_user_cannot_create_threads(self):
        self.client.logout()
        response = self.post(self.bob.id)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Thread.objects.count(), 0)

    def test_messages_page_shows_the_other_participant(self):
        self.post(self.bob.id)
        response = self.client.get(reverse('messages'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['second_person_profile'].user, self.bob)
