import json
import logging

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.conf import settings

from chat.models import ChatMessage, Thread

logger = logging.getLogger(__name__)

MAX_MESSAGE_LENGTH = 2000


def avatar_url(user):
    profile = getattr(user, 'profile', None)
    if profile is not None and profile.profileimg:
        return profile.profileimg.url
    return f'{settings.MEDIA_URL}blank-profile-picture.png'


class ChatConsumer(AsyncWebsocketConsumer):
    """Websocket endpoint for direct messages.

    The sender is always the authenticated user and the recipient is always
    the other participant of the thread. Nothing about identity is taken from
    the client payload.
    """

    async def connect(self):
        user = self.scope['user']
        if not user.is_authenticated:
            await self.close()
            return

        self.chat_room = f'user_chatroom_{user.id}'
        await self.channel_layer.group_add(self.chat_room, self.channel_name)
        await self.accept()

    async def disconnect(self, code):
        if hasattr(self, 'chat_room'):
            await self.channel_layer.group_discard(self.chat_room, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None):
        user = self.scope['user']

        try:
            payload = json.loads(text_data or '')
        except json.JSONDecodeError:
            logger.warning('Ignoring malformed websocket payload from user %s', user.id)
            return
        if not isinstance(payload, dict):
            return

        message = str(payload.get('message') or '').strip()
        if not message or len(message) > MAX_MESSAGE_LENGTH:
            return

        saved = await self.save_message(payload.get('thread_id'), user, message)
        if saved is None:
            logger.warning('User %s posted to a thread they cannot access', user.id)
            return

        response = json.dumps({
            'id': saved['id'],
            'sent_at': saved['sent_at'],
            'message': message,
            'sent_by': user.id,
            'thread_id': saved['thread_id'],
            'sender_profile_img_url': saved['sender_img'],
            'recipient_profile_img_url': saved['recipient_img'],
        })
        rooms = {self.chat_room, f"user_chatroom_{saved['recipient_id']}"}
        for room in rooms:
            await self.channel_layer.group_send(room, {'type': 'chat_message', 'text': response})

    async def chat_message(self, event):
        await self.send(text_data=event['text'])

    @database_sync_to_async
    def save_message(self, thread_id, user, text):
        try:
            thread_id = int(thread_id)
        except (TypeError, ValueError):
            return None

        thread = Thread.objects.by_user(user=user).filter(pk=thread_id).first()
        if thread is None:
            return None

        if thread.first_person_id == user.id:
            recipient = thread.second_person
        else:
            recipient = thread.first_person
        if recipient is None:
            return None

        message = ChatMessage.objects.create(thread=thread, user=user, message=text)
        return {
            'id': message.id,
            'sent_at': message.timestamp.isoformat(),
            'thread_id': thread.id,
            'recipient_id': recipient.id,
            'sender_img': avatar_url(user),
            'recipient_img': avatar_url(recipient),
        }
