"""Root URL configuration. Unit II: each app owns its URLs and is included here."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("accounts.urls")),
    path("skills/", include("competencies.urls")),
    path("courses/", include("catalog.urls")),
    path("assessments/", include("assessments.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
