from rest_framework.permissions import BasePermission


class IsAdminRole(BasePermission):
    message = "Admin role is required."

    def has_permission(self, request, view):
        user = request.user
        role = getattr(user, "role", None)
        return bool(user and user.is_authenticated and role == "ADMIN")
