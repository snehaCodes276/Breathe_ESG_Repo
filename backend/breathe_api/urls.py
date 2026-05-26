"""
URL configuration for breathe_api project.
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.generic import TemplateView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("accounts.urls")),
    path("api/ingestion/", include("ingestion.urls")),
    path("api/review/", include("review.urls")),
]

# React SPA (production build in frontend/dist)
frontend_dist = settings.REPO_ROOT / "frontend" / "dist"
if frontend_dist.exists():
    urlpatterns += [
        re_path(
            r"^(?!api/|admin/|media/|static/|assets/).*$",
            TemplateView.as_view(template_name="index.html"),
            name="spa",
        ),
    ]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
