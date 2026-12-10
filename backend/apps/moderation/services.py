from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.catalog.models import Track
from apps.core.models import AuditLog, Notification

from .models import ModerationAction, Report


@transaction.atomic
def create_report(*, reporter, track, reason, comment="") -> Report:
    """Create a report; a user may not report their own track (constraint #4)."""
    if track.created_by_id == reporter.pk:
        raise ValidationError("You cannot report your own track.")

    report = Report.objects.create(
        reporter=reporter, track=track, reason=reason, comment=comment
    )
    Track.objects.filter(pk=track.pk).update(report_count=F("report_count") + 1)
    return report


@transaction.atomic
def resolve_report(*, report, admin, status, reason="") -> Report:
    """Close a report and record the moderator's action + notification."""
    if status not in {Report.Status.DISMISSED, Report.Status.RESOLVED}:
        raise ValidationError("A report can only be dismissed or resolved.")

    report = Report.objects.select_for_update().get(pk=report.pk)
    report.status = status
    report.resolved_at = timezone.now()
    report.resolved_by = admin
    report.save(update_fields=["status", "resolved_at", "resolved_by"])

    ModerationAction.objects.create(
        admin=admin,
        track=report.track,
        triggered_by_report=report,
        action_type=ModerationAction.ActionType.DISMISS,
        reason=reason or "Report reviewed.",
    )
    AuditLog.objects.create(
        account=admin,
        action_type=f"report.{status}",
        target_entity="Report",
        target_id=report.id,
        metadata_json={"reason": reason},
    )
    Notification.objects.create(
        account=report.reporter,
        type=Notification.Type.REPORT_RESOLVED,
        payload={"report_id": str(report.id), "status": status},
    )
    return report
