import json
import random

from channels.generic.websocket import AsyncWebsocketConsumer


COOL_ADJECTIVES = [
    "Neon", "Silent", "Cosmic", "Pixel", "Rapid",
    "Mystic", "Shadow", "Golden", "Electric", "Lunar",
]

COOL_ANIMALS = [
    "Tiger", "Panda", "Falcon", "Fox", "Wolf",
    "Eagle", "Otter", "Dragon", "Koala", "Hawk",
]


def generate_anonymous_name():
    adjective = random.choice(COOL_ADJECTIVES)
    animal = random.choice(COOL_ANIMALS)
    number = random.randint(10, 99)
    return f"{adjective} {animal} {number}"


class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.room_code = self.scope["url_route"]["kwargs"]["room_code"]
        self.room_group_name = f"chat_{self.room_code}"

        self.username = generate_anonymous_name()

        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )

        await self.accept()

        await self.channel_layer.group_send(
            self.room_group_name,
            {
                "type": "system_message",
                "message": f"{self.username} joined the room.",
            }
        )

        await self.send(text_data=json.dumps({
            "type": "user_info",
            "username": self.username,
        }))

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

    async def receive(self, text_data):
        data = json.loads(text_data)
        message = data.get("message", "").strip()

        if not message:
            return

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