from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from inventory.models import Product, StockMovement, Warehouse

LEDGER_FIELDS = ("product", "warehouse", "direction", "quantity")
LEDGER_FIXED = "This field is fixed once the movement is recorded."


def drf_validation_error(exc):
    detail = getattr(exc, "message_dict", None) or exc.messages
    raise serializers.ValidationError(detail)


class WarehouseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Warehouse
        fields = ("id", "name", "location", "capacity")
        read_only_fields = ("id",)


class ProductSerializer(serializers.ModelSerializer):
    warehouses = serializers.PrimaryKeyRelatedField(
        many=True,
        queryset=Warehouse.objects.all(),
        required=False,
    )

    class Meta:
        model = Product
        fields = (
            "id",
            "sku",
            "name",
            "description",
            "unit_price",
            "stock_quantity",
            "warehouses",
            "is_active",
            "created_at",
        )
        read_only_fields = ("id", "stock_quantity", "created_at")


class StockMovementSerializer(serializers.ModelSerializer):
    class Meta:
        model = StockMovement
        fields = (
            "id",
            "account",
            "product",
            "warehouse",
            "direction",
            "quantity",
            "note",
            "created_at",
        )
        read_only_fields = ("id", "account", "created_at")

    def validate(self, attrs):
        if self.instance is None:
            return attrs
        errors = {}
        for field in LEDGER_FIELDS:
            if field not in attrs:
                continue
            incoming = attrs[field]
            current = getattr(self.instance, field)
            if field in ("product", "warehouse"):
                incoming = incoming.pk
                current = current.pk
            if incoming != current:
                errors[field] = LEDGER_FIXED
        if errors:
            raise serializers.ValidationError(errors)
        return attrs

    def create(self, validated_data):
        try:
            return StockMovement.objects.create(
                account=self.context["request"].user,
                **validated_data,
            )
        except DjangoValidationError as exc:
            drf_validation_error(exc)
