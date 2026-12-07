from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from common.metrics import metrics
from config.exceptions import not_found
from config.health import health, live


def service_urlpatterns(service, api_urls, internal_urls):
    schema = f"docs/{service}/schema/"
    patterns = [
        path("health/live/", live, name=f"{service}-live"),
        path("health/ready/", health, name=f"{service}-ready"),
        path("health/", health, name=f"{service}-health"),
        path("metrics/", metrics, name=f"{service}-metrics"),
        path("admin/", admin.site.urls),
        path("api/", include(api_urls)),
        path(
            schema,
            SpectacularAPIView.as_view(),
            name=f"{service}-public-schema",
        ),
        path(
            f"docs/{service}/",
            SpectacularSwaggerView.as_view(url=f"/{schema}"),
            name=f"{service}-public-docs",
        ),
        path(
            "api/schema/",
            SpectacularAPIView.as_view(),
            name=f"{service}-schema",
        ),
        path(
            "api/docs/",
            SpectacularSwaggerView.as_view(url=f"/{schema}"),
            name=f"{service}-docs",
        ),
        path("api/<path:unused>", not_found),
    ]
    if internal_urls:
        patterns.insert(6, path("", include(internal_urls)))
    return patterns
