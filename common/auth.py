from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed


class ServiceUser:
    """Identity taken from a JWT. The account row lives elsewhere."""

    is_authenticated = True
    is_anonymous = False
    is_staff = False
    is_superuser = False

    def __init__(self, pk, email, role):
        self.pk = pk
        self.id = pk
        self.email = email
        self.role = role

    def __str__(self):
        return self.email or str(self.pk)


class ServiceJWTAuthentication(JWTAuthentication):
    def get_user(self, validated_token):
        user_id = validated_token.get("user_id")
        if user_id is None:
            raise AuthenticationFailed("Token has no user id.")
        return ServiceUser(
            pk=user_id,
            email=validated_token.get("email", ""),
            role=validated_token.get("role", "STANDARD"),
        )
