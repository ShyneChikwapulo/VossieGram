import datetime

from channels.db import database_sync_to_async
from django.test import TransactionTestCase

from chat.models import ChatMessage, Thread
from chat.tests import make_user, socket_for


class MessagePayloadTests(TransactionTestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.thread = Thread.objects.create(first_person=self.alice, second_person=self.bob)

    async def test_delivered_messages_carry_their_id_and_timestamp(self):
        socket = socket_for(self.alice)
        await socket.connect()
        await socket.send_json_to({'message': 'hello', 'thread_id': self.thread.id})
        data = await socket.receive_json_from()
        saved = await database_sync_to_async(ChatMessage.objects.get)()
        self.assertEqual(data['id'], saved.id)
        self.assertEqual(datetime.datetime.fromisoformat(data['sent_at']), saved.timestamp)
        await socket.disconnect()
