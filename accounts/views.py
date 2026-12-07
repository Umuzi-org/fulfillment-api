from rest_framework.generics import RetrieveAPIView
from rest_framework.mixins import (
    CreateModelMixin,
    DestroyModelMixin,
    ListModelMixin,
    RetrieveModelMixin,
    UpdateModelMixin,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.viewsets import GenericViewSet
from rest_framework_simplejwt.views import TokenObtainPairView

from common.clients import account_has_history
from config.deletion import Conflict

from .models import Account, Role
from .permissions import IsAdminRole
from .serializers import (
    AccountSerializer,
    AccountWriteSerializer,
    EmailTokenObtainPairSerializer,
)


class EmailTokenObtainPairView(TokenObtainPairView):
    serializer_class = EmailTokenObtainPairSerializer


class MeView(RetrieveAPIView):
    serializer_class = AccountSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user


class AccountViewSet(
    CreateModelMixin,
    ListModelMixin,
    RetrieveModelMixin,
    UpdateModelMixin,
    DestroyModelMixin,
    GenericViewSet,
):
    serializer_class = AccountWriteSerializer
    queryset = Account.objects.all()
    protected_message = (
        "An account with stock movements or orders cannot be removed."
    )

    def get_queryset(self):
        if getattr(self.request.user, "role", None) == Role.ADMIN:
            return Account.objects.all()
        return Account.objects.filter(pk=self.request.user.pk)

    def get_permissions(self):
        if self.action in ("list", "create", "destroy"):
            return [IsAdminRole()]
        return [IsAuthenticated()]

    def perform_destroy(self, instance):
        if instance.pk == self.request.user.pk:
            raise Conflict("You cannot remove your own account.")
        if account_has_history(instance.pk):
            raise Conflict(self.protected_message)
        instance.delete()
