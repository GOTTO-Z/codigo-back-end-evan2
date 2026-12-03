from functools import wraps

from django.shortcuts import redirect
from django.utils import timezone

from .models import Sesion


def sesion_requerida(vista):
    """Permite el acceso solo si la cookie corresponde a una sesión vigente."""
    @wraps(vista)
    def envoltura(request, *args, **kwargs):
        sesion_id = request.COOKIES.get('sesion_id')

        if sesion_id:
            sesion = Sesion.objects.select_related('usuario').filter(
                session_id=sesion_id,
                revocada=False,
                expira__gt=timezone.now()
            ).first()

            if sesion:
                request.sesion = sesion
                request.user = sesion.usuario
                return vista(request, *args, **kwargs)


        respuesta = redirect('login_pagina')
        respuesta.delete_cookie('sesion_id')
        return respuesta

    return envoltura