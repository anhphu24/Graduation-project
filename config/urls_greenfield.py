"""Admin and Phase 3.1.1 API foundation URLs."""
from django.conf import settings
from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/v1/', include('api.urls')),
]

# API documentation is public only in local DEBUG mode.
schema_view = SpectacularAPIView.as_view()
docs_view = SpectacularSwaggerView.as_view(url_name='api-schema')
if not settings.DEBUG:
    schema_view = staff_member_required(schema_view)
    docs_view = staff_member_required(docs_view)
urlpatterns += [
    path('api/schema/', schema_view, name='api-schema'),
    path('api/docs/', docs_view, name='api-docs'),
]
