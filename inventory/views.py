from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.mixins import (
    CreateModelMixin,
    DestroyModelMixin,
    ListModelMixin,
    RetrieveModelMixin,
    UpdateModelMixin,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.viewsets import GenericViewSet, ModelViewSet

from accounts.permissions import IsAdminRole
from common.clients import product_is_on_an_order
from config.deletion import Conflict, SafeDestroyMixin
from inventory.models import Product, StockMovement, Warehouse
from inventory.serializers import (
    ProductSerializer,
    StockMovementSerializer,
    WarehouseSerializer,
    drf_validation_error,
)


class WarehouseViewSet(SafeDestroyMixin, ModelViewSet):
    queryset = Warehouse.objects.order_by("name")
    serializer_class = WarehouseSerializer
    protected_message = (
        "A warehouse with stock movements cannot be removed."
    )

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsAuthenticated()]
        return [IsAdminRole()]


class ProductViewSet(SafeDestroyMixin, ModelViewSet):
    queryset = Product.objects.prefetch_related("warehouses").order_by("sku")
    serializer_class = ProductSerializer
    protected_message = (
        "A product with stock movements or order lines cannot be removed."
    )

    def get_queryset(self):
        products = super().get_queryset()
        if getattr(self.request.user, "role", None) != "ADMIN":
            return products.filter(is_active=True)
        return products

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsAuthenticated()]
        return [IsAdminRole()]

    def perform_destroy(self, instance):
        if product_is_on_an_order(instance.pk):
            raise Conflict(self.protected_message)
        super().perform_destroy(instance)


class StockMovementViewSet(
    CreateModelMixin,
    ListModelMixin,
    RetrieveModelMixin,
    UpdateModelMixin,
    DestroyModelMixin,
    GenericViewSet,
):
    serializer_class = StockMovementSerializer
    queryset = StockMovement.objects.order_by("-created_at")

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAdminRole()]
        return [IsAuthenticated()]

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except DjangoValidationError as exc:
            drf_validation_error(exc)
