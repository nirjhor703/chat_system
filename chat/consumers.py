import asyncio
import json
import random
from datetime import datetime

import redis.asyncio as redis
from channels.generic.websocket import AsyncWebsocketConsumer
from django.conf import settings


COOL_ADJECTIVES = [
    "Neon", "Silent", "Cosmic", "Pixel", "Rapid",
    "Mystic", "Shadow", "Golden", "Electric", "Lunar",
]

COOL_ANIMALS = [
    "Tiger", "Panda", "Falcon", "Fox", "Wolf",
    "Eagle", "Otter", "Dragon", "Koala", "Hawk",
]

MAX_HISTORY_MESSAGES = 100
EMPTY_ROOM_GRACE_SECONDS = 60
ACTIVE_ROOM_TTL_SECONDS = 60 * 60 * 6


def generate_anonymous_name():
    adjective = random.choice(COOL_ADJECTIVES)
    animal = random.choice(COOL_ANIMALS)
    number = random.randint(10, 99)
    return f"{adjective} {animal} {number}"


def get_redis_client():
    redis_url = getattr(settings, "REDIS_URL", None)

    if not redis_url:
        return None

    return redis.from_url(
        redis_url,
        decode_responses=True,
    )


class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.room_code = self.scope["url_route"]["kwargs"]["room_code"]
        self.room_group_name = f"chat_{self.room_code}"
        self.username = generate_anonymous_name()

        self.redis_client = get_redis_client()
        self.history_key = f"ghostroom:history:{self.room_code}"
        self.active_users_key = f"ghostroom:active_users:{self.room_code}"

        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )

        await self.accept()

        if self.redis_client:
            await self.redis_client.incr(self.active_users_key)
            await self.redis_client.persist(self.history_key)
            await self.redis_client.persist(self.active_users_key)

        await self.send(text_data=json.dumps({
            "type": "user_info",
            "username": self.username,
        }))

        await self.send_chat_history()

        await self.channel_layer.group_send(
            self.room_group_name,
            {
                "type": "system_message",
                "message": f"{self.username} joined the room.",
            }
        )

    async def disconnect(self, close_code):
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                "type": "system_message",
                "message": f"{self.username} left the room.",
            }
        )

        await self.channel_layer.group_discard(
            self.room_group_name,
            self.channel_name
        )

        if self.redis_client:
            try:
                active_count = await self.redis_client.decr(self.active_users_key)

                if active_count <= 0:
                    await self.redis_client.set(self.active_users_key, 0)
                    asyncio.create_task(self.expire_room_if_still_empty())

            except Exception:
                pass

    async def expire_room_if_still_empty(self):
        await asyncio.sleep(EMPTY_ROOM_GRACE_SECONDS)

        try:
            active_count = await self.redis_client.get(self.active_users_key)
            active_count = int(active_count or 0)

            if active_count <= 0:
                await self.redis_client.delete(self.history_key)
                await self.redis_client.delete(self.active_users_key)

        except Exception:
            pass

    async def send_chat_history(self):
        if not self.redis_client:
            return

        try:
            raw_messages = await self.redis_client.lrange(self.history_key, 0, -1)

            history = []

            for raw_message in raw_messages:
                try:
                    history.append(json.loads(raw_message))
                except json.JSONDecodeError:
                    continue

            if history:
                await self.send(text_data=json.dumps({
                    "type": "chat_history",
                    "messages": history,
                }))

        except Exception:
            pass

    async def save_message_to_history(self, username, message):
        if not self.redis_client:
            return

        message_data = {
            "username": username,
            "message": message,
            "timestamp": datetime.utcnow().isoformat(),
        }

        try:
            await self.redis_client.rpush(
                self.history_key,
                json.dumps(message_data)
            )

            await self.redis_client.ltrim(
                self.history_key,
                -MAX_HISTORY_MESSAGES,
                -1
            )

            await self.redis_client.expire(
                self.history_key,
                ACTIVE_ROOM_TTL_SECONDS
            )

        except Exception:
            pass

    async def receive(self, text_data):
        data = json.loads(text_data)

        event_type = data.get("type")

        if event_type == "typing":
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    "type": "typing_status",
                    "username": self.username,
                    "sender_channel_name": self.channel_name,
                    "is_typing": data.get("is_typing", False),
                }
            )
            return

        message = data.get("message", "").strip()

        if not message:
            return

        await self.save_message_to_history(self.username, message)

        await self.channel_layer.group_send(
            self.room_group_name,
            {
                "type": "chat_message",
                "message": message,
                "username": self.username,
                "sender_channel_name": self.channel_name,
            }
        )

    async def chat_message(self, event):
        is_me = event["sender_channel_name"] == self.channel_name

        await self.send(text_data=json.dumps({
            "type": "chat_message",
            "message": event["message"],
            "username": event["username"],
            "is_me": is_me,
        }))

    async def system_message(self, event):
        await self.send(text_data=json.dumps({
            "type": "system_message",
            "message": event["message"],
        }))

    async def typing_status(self, event):
        is_me = event["sender_channel_name"] == self.channel_name

        if is_me:
            return

        await self.send(text_data=json.dumps({
            "type": "typing_status",
            "username": event["username"],
            "is_typing": event["is_typing"],
        }))