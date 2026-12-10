from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import ImportJob
from .serializers import ImportCreateSerializer, ImportJobSerializer
from .services import ImportFailure, start_import


class ImportListCreateView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "spotify_import"

    def get_throttles(self):
        # Only creating a job costs anything; polling must stay cheap.
        if self.request.method == "POST":
            return [ScopedRateThrottle()]
        return []

    def get(self, request):
        jobs = ImportJob.objects.filter(requested_by=request.user)
        return Response(ImportJobSerializer(jobs, many=True).data)

    def post(self, request):
        serializer = ImportCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            job = start_import(request.user, serializer.validated_data["spotify_url"])
        except ImportFailure as exc:
            return Response(
                {"code": exc.code, "detail": str(exc)},
                status=exc.status_code,
            )

        return Response(
            ImportJobSerializer(job).data, status=status.HTTP_202_ACCEPTED
        )

    def delete(self, request):
        """Clear completed/failed jobs. Active jobs keep running."""
        queryset = ImportJob.objects.filter(requested_by=request.user).exclude(
            status__in=ImportJob.ACTIVE_STATUSES
        )
        cleared = queryset.count()
        queryset.delete()
        return Response({"cleared": cleared})


class ImportDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def _job_for(self, request, pk) -> ImportJob:
        job = get_object_or_404(ImportJob, pk=pk)
        if job.requested_by_id != request.user.pk and not request.user.is_admin:
            return None
        return job

    def get(self, request, pk):
        job = self._job_for(request, pk)
        if job is None:
            return Response(
                {"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND
            )
        return Response(ImportJobSerializer(job).data)

    def delete(self, request, pk):
        job = self._job_for(request, pk)
        if job is None:
            return Response(
                {"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND
            )
        if job.is_active:
            return Response(
                {
                    "code": "import_active",
                    "detail": "An active import cannot be cleared.",
                },
                status=status.HTTP_409_CONFLICT,
            )
        job.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
