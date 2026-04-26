from django.urls import path
from . import views

app_name = "chat"

urlpatterns = [
    path("", views.landing_page, name="landing"),
    path("start/", views.start_temporary_chat, name="start_temporary_chat"),
    path("room/<str:room_code>/", views.chat_room, name="chat_room"),
]