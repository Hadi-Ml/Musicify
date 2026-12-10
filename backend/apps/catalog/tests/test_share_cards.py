from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APIClient

from apps.lyrics.models import Lyrics


def _client(account) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=account)
    return client


def _share(user, track) -> str:
    response = _client(user).post(f"/api/songs/{track.id}/share/")
    assert response.status_code == 201, response.data
    return response.data["share"]["token"]


def _card(token: str) -> str:
    response = APIClient().get(f"/share/{token}/")
    assert response.status_code == 200, response.content
    return response.content.decode("utf-8")


def test_share_link_html_has_open_graph_tags_and_redirects_to_the_player(
    user, track, tmp_path
):
    Lyrics.objects.create(
        track=track,
        version_number=1,
        lrc_text="[00:02.00]First real lyric line",
        source=Lyrics.Source.MANUAL,
        is_active=True,
    )

    with override_settings(MEDIA_ROOT=tmp_path):
        token = _share(user, track)
        html = _card(token)

    assert 'property="og:type" content="music.song"' in html
    assert 'property="og:title" content="Test Track — Unknown artist"' in html
    assert "First real lyric line" in html
    assert f'property="og:url" content="http://testserver/share/{token}"' in html
    assert f'http-equiv="refresh" content="0; url=http://testserver/listen/{token}"' in html
    assert f'href="http://testserver/listen/{token}"' in html


def test_share_card_falls_back_to_the_cover_art_in_open_graph(
    user, track, tmp_path
):
    from apps.catalog.models import Artwork

    artwork = Artwork.objects.create(
        sha256="d" * 64,
        storage_path="artwork/demo.jpg",
        mime="image/jpeg",
        size_bytes=9,
    )
    track.artwork = artwork
    track.save(update_fields=["artwork"])

    with override_settings(MEDIA_ROOT=tmp_path):
        token = _share(user, track)
        html = _card(token)

    assert f"/api/artwork/{artwork.sha256}/?share={token}" in html
    assert f"/api/share/{token}/poster.png" not in html


def test_uploaded_poster_is_served_and_used_in_the_link_preview(user, track, tmp_path):
    poster = b"\x89PNG\r\n\x1a\nfake-poster"

    with override_settings(MEDIA_ROOT=tmp_path):
        token = _share(user, track)
        uploaded = _client(user).post(
            f"/api/share/{token}/poster.png",
            {"poster": SimpleUploadedFile("poster.png", poster, content_type="image/png")},
            format="multipart",
        )
        assert uploaded.status_code == 200, uploaded.data

        card = _card(token)
        assert f"/api/share/{token}/poster.png" in card

        served = APIClient().get(f"/api/share/{token}/poster.png")
        assert served.status_code == 200
        assert served["Content-Type"] == "image/png"
        assert b"".join(served.streaming_content) == poster


def test_only_the_link_creator_can_upload_the_poster(user, other_user, track, tmp_path):
    poster = SimpleUploadedFile("poster.png", b"\x89PNG\r\n\x1a\n", content_type="image/png")

    with override_settings(MEDIA_ROOT=tmp_path):
        token = _share(user, track)
        response = _client(other_user).post(
            f"/api/share/{token}/poster.png",
            {"poster": poster},
            format="multipart",
        )

    assert response.status_code == 403
    assert response.data["detail"] == "Not your share link."


def test_expired_or_revoked_share_card_is_not_available(user, track, tmp_path):
    with override_settings(MEDIA_ROOT=tmp_path):
        token = _share(user, track)
        _client(user).delete(f"/api/songs/{track.id}/share/")
        response = APIClient().get(f"/share/{token}/")

    assert response.status_code == 404
    assert b"no longer available" in response.content
