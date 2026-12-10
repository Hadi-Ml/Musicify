import pytest
from django.test import override_settings

from apps.ingest import services
from apps.ingest.models import ImportJob
from apps.ingest.tasks import import_spotify

TRACK_URL = "https://open.spotify.com/track/abcdefghij"


@pytest.fixture
def queued(monkeypatch):
    monkeypatch.setattr(services, "is_available", lambda: True)
    monkeypatch.setattr(import_spotify, "delay", lambda *args, **kwargs: None)


@override_settings(SPOTIFY_IMPORT_ENABLED=False)
def test_create_is_forbidden_when_disabled(api_client, user):
    api_client.force_authenticate(user)
    response = api_client.post("/api/imports/", {"spotify_url": TRACK_URL}, format="json")
    assert response.status_code == 403
    assert response.data["code"] == "import_disabled"


def test_create_rejects_non_spotify_url(api_client, user):
    api_client.force_authenticate(user)
    response = api_client.post(
        "/api/imports/", {"spotify_url": "https://example.com/song"}, format="json"
    )
    assert response.status_code == 400


def test_create_queues_job(api_client, user, queued):
    api_client.force_authenticate(user)
    response = api_client.post("/api/imports/", {"spotify_url": TRACK_URL}, format="json")

    assert response.status_code == 202
    assert response.data["status"] == "queued"
    assert ImportJob.objects.filter(requested_by=user).count() == 1


def test_create_conflicts_with_active_job(api_client, user, queued):
    ImportJob.objects.create(
        requested_by=user, spotify_url=TRACK_URL, status=ImportJob.Status.RUNNING
    )
    api_client.force_authenticate(user)
    response = api_client.post("/api/imports/", {"spotify_url": TRACK_URL}, format="json")

    assert response.status_code == 409
    assert response.data["code"] == "import_already_running"


def test_list_only_returns_own_jobs(api_client, user, other_user):
    ImportJob.objects.create(requested_by=user, spotify_url=TRACK_URL)
    ImportJob.objects.create(requested_by=other_user, spotify_url=TRACK_URL + "2")

    api_client.force_authenticate(user)
    response = api_client.get("/api/imports/")

    assert response.status_code == 200
    assert len(response.data) == 1


def test_detail_is_hidden_from_other_users(api_client, user, other_user):
    job = ImportJob.objects.create(requested_by=other_user, spotify_url=TRACK_URL)

    api_client.force_authenticate(user)
    response = api_client.get(f"/api/imports/{job.id}/")

    assert response.status_code == 404


def test_detail_is_visible_to_admin(api_client, admin_user, user):
    job = ImportJob.objects.create(requested_by=user, spotify_url=TRACK_URL)

    api_client.force_authenticate(admin_user)
    response = api_client.get(f"/api/imports/{job.id}/")

    assert response.status_code == 200
    assert response.data["id"] == str(job.id)


def test_create_requires_authentication(api_client):
    response = api_client.post("/api/imports/", {"spotify_url": TRACK_URL}, format="json")
    assert response.status_code in (401, 403)


def test_progress_fields_are_exposed(api_client, user):
    job = ImportJob.objects.create(
        requested_by=user,
        spotify_url=TRACK_URL,
        status=ImportJob.Status.RUNNING,
        total=4,
        landed=1,
        skipped=1,
        failed=1,
    )
    api_client.force_authenticate(user)
    response = api_client.get(f"/api/imports/{job.id}/")

    assert response.status_code == 200
    assert response.data["processed"] == 3
    assert response.data["progress"] == 75


def test_clear_finished_imports_keeps_active_jobs(api_client, user):
    queued = ImportJob.objects.create(
        requested_by=user, spotify_url=TRACK_URL, status=ImportJob.Status.QUEUED
    )
    running = ImportJob.objects.create(
        requested_by=user, spotify_url=TRACK_URL + "r", status=ImportJob.Status.RUNNING
    )
    ImportJob.objects.create(
        requested_by=user, spotify_url=TRACK_URL + "s", status=ImportJob.Status.SUCCEEDED
    )
    ImportJob.objects.create(
        requested_by=user, spotify_url=TRACK_URL + "f", status=ImportJob.Status.FAILED
    )

    api_client.force_authenticate(user)
    response = api_client.delete("/api/imports/")

    assert response.status_code == 200
    assert response.data["cleared"] == 2
    assert set(ImportJob.objects.values_list("id", flat=True)) == {queued.id, running.id}


def test_active_import_cannot_be_deleted(api_client, user):
    job = ImportJob.objects.create(
        requested_by=user, spotify_url=TRACK_URL, status=ImportJob.Status.RUNNING
    )
    api_client.force_authenticate(user)
    response = api_client.delete(f"/api/imports/{job.id}/")

    assert response.status_code == 409
    assert response.data["code"] == "import_active"
