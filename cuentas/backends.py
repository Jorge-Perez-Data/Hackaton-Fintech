from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.models import User
from django.db.models import Q

from cobros.models import Receptor
from cobros.utils import normalize_rut, validate_chilean_rut


class EmailRutPhoneBackend(ModelBackend):
    """Permite iniciar sesión con django.contrib.auth con correo o RUT (con o sin puntos y guion)."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        identifier = (username or kwargs.get("identifier") or "").strip()
        if not identifier or not password:
            return None

        user = None
        if "@" in identifier:
            email = identifier.lower()
            user = User.objects.filter(Q(username__iexact=email) | Q(email__iexact=email)).first()
        elif validate_chilean_rut(identifier):
            rec = Receptor.objects.select_related("user").filter(rut__iexact=normalize_rut(identifier)).first()
            user = rec.user if rec else None
        else:
            # Usuarios antiguos cuyo username no es un correo
            user = User.objects.filter(username__iexact=identifier).first()

        if user and user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
