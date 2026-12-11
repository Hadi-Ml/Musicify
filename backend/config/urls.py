from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from apps.accounts.views import (
    GitHubLoginView,
    GoogleLoginView,
    LoginView,
    LogoutView,
    RegisterView,
    TokenRefreshView,
)
from apps.catalog.views import ShareCardView
from apps.core.views import health

urlpatterns = [
    # The Django process only serves the API and admin. Opening the bare
    # backend origin should land on the Vue app, not a 404.
    path(
        "",
        RedirectView.as_view(url=settings.FRONTEND_URL, permanent=False),
        name="frontend-root",
    ),
    path("admin/", admin.site.urls),
    # allauth browser URLs are still mounted so the Google provider callback and
    # email-confirmation links reverse correctly.
    path("accounts/", include("allauth.urls")),
    path("api/health/", health, name="health"),
    path("health", health, name="health-plain"),
    path("health/", health, name="health-plain-slash"),
    # Public share links: the first response carries Open Graph tags for phone
    # link previews, then redirects to the Vue player at /listen/<token>.
    path("share/<str:token>", ShareCardView.as_view(), name="share-card"),
    path("share/<str:token>/", ShareCardView.as_view()),
    path("api/", include("apps.catalog.urls")),
    path("api/", include("apps.lyrics.urls")),
    path("api/", include("apps.ingest.urls")),
    # Registration: our view replaces the library's default (adds display_name
    # and a dedicated throttle), then the library's verify/resend routes follow.
    path(
        "api/auth/registration/",
        RegisterView.as_view(),
        name="rest_register",
    ),
    path("api/auth/registration/", include("dj_rest_auth.registration.urls")),
    # Auth mutations overridden to add lockout checks and token mirroring.
    path("api/auth/login/", LoginView.as_view(), name="rest_login"),
    path("api/auth/logout/", LogoutView.as_view(), name="rest_logout"),
    path(
        "api/auth/token/refresh/",
        TokenRefreshView.as_view(),
        name="token_refresh",
    ),
    path("api/auth/google/", GoogleLoginView.as_view(), name="google_login_api"),
    path("api/auth/github/", GitHubLoginView.as_view(), name="github_login_api"),
    # Remaining dj-rest-auth endpoints (user details, password reset/change,
    # token verify).
    path("api/auth/", include("dj_rest_auth.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
