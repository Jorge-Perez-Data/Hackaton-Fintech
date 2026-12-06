from django.conf import settings
from django.db import models


class LlaveAcceso(models.Model):
    """Passkey de un equipo (huella / Face ID). Solo la llave pública: la biometría nunca sale del teléfono."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="llaves_acceso")
    credential_id = models.CharField(max_length=512, unique=True)
    public_key = models.BinaryField()
    sign_count = models.PositiveBigIntegerField(default=0)
    nombre = models.CharField(max_length=60, default="Este equipo")
    creada = models.DateTimeField(auto_now_add=True)
    ultimo_uso = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-creada"]

    def __str__(self):
        return f"{self.nombre} ({self.user_id})"
