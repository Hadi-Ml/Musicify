from django.urls import path

from .views import (
    LyricsRefreshView,
    LyricsStatusView,
    LyricsUploadView,
    LyricsView,
)

app_name = "lyrics"

urlpatterns = [
    path("songs/<uuid:pk>/lyrics/", LyricsView.as_view(), name="lyrics"),
    path("songs/<uuid:pk>/lyrics/upload/", LyricsUploadView.as_view(), name="lyrics-upload"),
    path("songs/<uuid:pk>/lyrics/refresh/", LyricsRefreshView.as_view(), name="lyrics-refresh"),
    path("songs/<uuid:pk>/lyrics/status/", LyricsStatusView.as_view(), name="lyrics-status"),
]
