from django.conf import settings
from django.db import models
from django.utils import timezone

# Create your models here.
class Prenda(models.Model):
    nombre = models.CharField(max_length=100)
    descripcion = models.TextField()
    disponible = models.BooleanField(default=True)

    imagen = models.ImageField(upload_to='prendas/', null=True, blank=True)

    def __str__(self):
        return self.nombre

class Conjunto(models.Model):
    pass


class Sesion(models.Model):
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='sesiones'
    )
    session_id = models.CharField(max_length=64, unique=True)   # el valor que va en la cookie
    refresh_jti = models.CharField(max_length=255)              # identifica el refresh token actual
    creada = models.DateTimeField(auto_now_add=True)
    expira = models.DateTimeField()
    revocada = models.BooleanField(default=False)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)

    def esta_vigente(self):
        return not self.revocada and self.expira > timezone.now()

    def __str__(self):
        return f'{self.usuario} - {"revocada" if self.revocada else "activa"}'