import secrets
import string

from django.shortcuts import render, redirect


def generate_room_code(length=8):
    characters = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(characters) for _ in range(length))


def landing_page(request):
    return render(request, "chat/landing.html")


def start_temporary_chat(request):
    room_code = generate_room_code()
    return redirect("chat:chat_room", room_code=room_code)


def chat_room(request, room_code):
    context = {
        "room_code": room_code,
    }
    return render(request, "chat/room.html", context)