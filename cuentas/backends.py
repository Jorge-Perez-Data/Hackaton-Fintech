from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.models import User
from django.db.models import Q

from cobros.models import Receptor
from cobros.utils import normalize_phone, normalize_rut


class EmailRutPhoneBackend(ModelBackend):
    """Permite iniciar sesión con django.contrib.auth usando correo, RUT o número de teléfono."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        identifier = (username or kwargs.get("identifier") or "").strip()
        if not identifier or not password:
            return None

        email_cand = identifier.lower()
        rut_cand = normalize_rut(identifier)
        phone_cand = normalize_phone(identifier)

        user = User.objects.filter(Q(username__iexact=email_cand) | Q(email__iexact=email_cand)).first()
        if not user:
            q = Q()
            if rut_cand:
                q |= Q(rut__iexact=rut_cand)
            if phone_cand:
                q |= Q(telefono=phone_cand)
            if q:
                rec = Receptor.objects.select_related("user").filter(q).first()
                if rec:
                    user = rec.user

        if user and user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
