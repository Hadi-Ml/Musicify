from django.urls import path

from .views import (
    ArtworkView,
    AudioStreamView,
    DownloadView,
    HomeFeedView,
    SharedTrackView,
    SharePosterFileView,
    SongDetailView,
    SongListCreateView,
    TrackShareView,
)

app_name = "catalog"

urlpatterns = [
    path("home/", HomeFeedView.as_view(), name="home-feed"),
    path("songs/", SongListCreateView.as_view(), name="song-list"),
    path("songs/<uuid:pk>/", SongDetailView.as_view(), name="song-detail"),
    path("songs/<uuid:pk>/download/", DownloadView.as_view(), name="song-download"),
    path("songs/<uuid:pk>/share/", TrackShareView.as_view(), name="song-share"),
    path("share/<str:token>/", SharedTrackView.as_view(), name="shared-track"),
    path(
        "share/<str:token>/poster.png",
        SharePosterFileView.as_view(),
        name="share-poster",
    ),
    path("audio/<str:sha256>/", AudioStreamView.as_view(), name="audio-stream"),
    path("artwork/<str:sha256>/", ArtworkView.as_view(), name="artwork"),
]
