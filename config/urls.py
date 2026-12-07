"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import include, path
from django.views.generic import TemplateView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from common.clients import (
    account_movements_in_use,
    account_orders_in_use,
    product_orders_in_use,
)
from common.metrics import metrics
from config.exceptions import not_found
from config.health import health, live

urlpatterns = [
    path(
        '',
        TemplateView.as_view(template_name='index.html'),
        name='frontend',
    ),
    path('health/live/', live, name='health-live'),
    path('health/ready/', health, name='health-ready'),
    path('health/', health, name='health'),
    path('metrics/', metrics, name='metrics'),
    path('admin/', admin.site.urls),
    path('api/', include('accounts.urls')),
    path('api/', include('inventory.urls')),
    path('api/', include('orders.urls')),
    path(
        'internal/inventory/accounts/<int:account_id>/',
        account_movements_in_use,
    ),
    path(
        'internal/orders/accounts/<int:account_id>/',
        account_orders_in_use,
    ),
    path(
        'internal/orders/products/<int:product_id>/',
        product_orders_in_use,
    ),
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path(
        'api/docs/',
        SpectacularSwaggerView.as_view(url_name='schema'),
        name='docs',
    ),
    path('api/<path:unused>', not_found),
]

handler404 = 'config.exceptions.not_found'
handler500 = 'config.exceptions.server_error'
