"""Authentication helpers for endpoints embedded in HTML media elements.

``<audio src="...">`` and ``<img src="...">`` cannot attach an Authorization
header. Media URLs therefore accept the same access token as a ``token`` query
parameter; the token is validated exactly like a bearer header.
"""

from __future__ import annotations

from rest_framework_simplejwt.authentication import JWTAuthentication


class MediaJWTAuthentication(JWTAuthentication):
    """Authenticate with ``?token=<access>`` for media URLs.

    Query-string tokens end up in server logs and browser history, so they are
    only accepted on the endpoints that cannot attach an Authorization header:
    audio/artwork streams and the download link.
    """

    @staticmethod
    def _accepts_query_token(request) -> bool:
        path = request.path
        if path.startswith(("/api/audio/", "/api/artwork/")):
            return True
        return path.startswith("/api/songs/") and path.endswith("/download/")

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is not None:
            return result

        if not self._accepts_query_token(request):
            return None
        raw = request.query_params.get("token")
        if not raw:
            return None
        validated = self.get_validated_token(raw)
        return self.get_user(validated), validated
