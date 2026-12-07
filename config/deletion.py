from django.db.models.deletion import ProtectedError
from rest_framework.exceptions import APIException


class Conflict(APIException):
    status_code = 409
    default_detail = "This record is still in use and cannot be removed."
    default_code = "conflict"


class ServiceUnavailable(APIException):
    status_code = 503
    default_detail = "A downstream service is unavailable."
    default_code = "service_unavailable"


class SafeDestroyMixin:
    """Turn a protected foreign key into a 409 instead of a database error."""

    protected_message = (
        "This record is still in use and cannot be removed."
    )

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except ProtectedError:
            raise Conflict(self.protected_message)
