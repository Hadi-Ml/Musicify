"""Celery entry point for Spotify imports."""

from __future__ import annotations

import logging

from celery import shared_task

from .models import ImportJob
from .services import process_job

logger = logging.getLogger(__name__)


@shared_task
def import_spotify(job_id):
    """Run one import job. The job row itself carries the progress."""
    job = ImportJob.objects.filter(pk=job_id).first()
    if job is None:
        logger.warning("import_spotify: job %s no longer exists", job_id)
        return {"job_id": str(job_id), "status": "missing"}

    process_job(job)
    return {
        "job_id": str(job.id),
        "status": job.status,
        "landed": job.landed,
        "skipped": job.skipped,
        "failed": job.failed,
        "error_code": job.error_code,
    }
