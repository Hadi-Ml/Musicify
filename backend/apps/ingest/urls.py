from django.urls import path

from .views import ImportDetailView, ImportListCreateView

app_name = "ingest"

urlpatterns = [
    path("imports/", ImportListCreateView.as_view(), name="import-list"),
    path("imports/<uuid:pk>/", ImportDetailView.as_view(), name="import-detail"),
]
