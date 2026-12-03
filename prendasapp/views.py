import json
from functools import wraps

from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.contrib.auth import authenticate
from django.views.decorators.http import require_POST

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.authentication import BaseAuthentication, SessionAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser

from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.exceptions import TokenError

from .models import Prenda


# =====================================================
# AUTENTICACION WEB MEDIANTE SESION DJANGO
# =====================================================


def sesion_web_requerida(vista):
    """
    Comprueba que exista una sesión web válida.
    Renueva el Access Token cuando expira.
    """

    @wraps(vista)
    def funcion(request, *args, **kwargs):
        access = request.session.get("access")
        refresh = request.session.get("refresh")

        if not access or not refresh:
            request.session.flush()
            return redirect("/")

        try:
            AccessToken(access)
        except TokenError:
            try:
                serializer = TokenRefreshSerializer(data={"refresh": refresh})
                serializer.is_valid(raise_exception=True)

                nuevos_tokens = serializer.validated_data
                request.session["access"] = nuevos_tokens["access"]

                if "refresh" in nuevos_tokens:
                    request.session["refresh"] = nuevos_tokens["refresh"]
            except Exception:
                request.session.flush()
                return redirect("/")

        return vista(request, *args, **kwargs)

    return funcion


# =====================================================
# AUTENTICACION JWT DESDE LA SESION WEB
# =====================================================


class SessionJWTAuthentication(BaseAuthentication):
    """
    Permite que las API REST utilicen el JWT almacenado
    en la sesión Django cuando no reciben un Bearer Token.

    También renueva automáticamente el Access Token.
    """

    def authenticate(self, request):
        access = request.session.get("access")
        refresh = request.session.get("refresh")

        # Si no hay sesión JWT, permite continuar con
        # el siguiente método de autenticación.
        if not access and not refresh:
            return None

        if not access or not refresh:
            request.session.flush()
            raise AuthenticationFailed("Sesión expirada. Inicia sesión nuevamente.")

        # Exigir CSRF cuando se utiliza autenticación por sesión.
        SessionAuthentication().enforce_csrf(request)

        jwt_auth = JWTAuthentication()

        try:
            validated_token = jwt_auth.get_validated_token(access)
        except TokenError:
            # Access vencido: intentar renovar con Refresh.
            try:
                serializer = TokenRefreshSerializer(data={"refresh": refresh})
                serializer.is_valid(raise_exception=True)

                nuevos_tokens = serializer.validated_data
                request.session["access"] = nuevos_tokens["access"]

                if "refresh" in nuevos_tokens:
                    request.session["refresh"] = nuevos_tokens["refresh"]

                validated_token = jwt_auth.get_validated_token(
                    request.session["access"]
                )
            except Exception:
                request.session.flush()
                raise AuthenticationFailed(
                    "Tu sesión ha expirado. Inicia sesión nuevamente."
                )

        try:
            usuario = jwt_auth.get_user(validated_token)

            if not usuario.is_active:
                request.session.flush()
                raise AuthenticationFailed("Usuario desactivado.")
        except AuthenticationFailed:
            request.session.flush()
            raise

        return (usuario, validated_token)


# =====================================================
# UTILIDADES DE PRENDAS
# =====================================================


def validar_prenda(nombre, descripcion, imagen=None, imagen_obligatoria=False):
    errores = []
    nombre = (nombre or "").strip() if isinstance(nombre, str) else ""
    descripcion = (descripcion or "").strip() if isinstance(descripcion, str) else ""

    if not nombre:
        errores.append("La prenda no puede estar sin nombre.")
    elif len(nombre) < 3:
        errores.append("El nombre debe tener un mínimo de 3 caracteres.")
    elif len(nombre) > 100:
        errores.append("El nombre no puede superar los 100 caracteres.")

    if not descripcion:
        errores.append("La descripción es obligatoria.")
    elif len(descripcion) < 5:
        errores.append("La descripción debe tener un mínimo de 5 caracteres.")

    if imagen_obligatoria and not imagen:
        errores.append("La imagen es obligatoria.")
    elif imagen and not getattr(imagen, "content_type", "").startswith("image/"):
        errores.append("Solo se puede subir una imagen válida como archivo.")

    return errores


def prenda_a_dict(prenda):
    return {
        "id": prenda.id,
        "nombre": prenda.nombre,
        "descripcion": prenda.descripcion,
        "imagen": prenda.imagen.url if prenda.imagen else None,
        "disponible": prenda.disponible,
    }


def a_booleano(valor):
    if isinstance(valor, bool):
        return valor
    if valor is None:
        return False
    return str(valor).strip().lower() in ("true", "1", "on", "si", "sí")


# =====================================================
# LOGIN Y LOGOUT (WEB + API)
# =====================================================


def login_pagina(request):
    if request.session.get("access") and request.session.get("refresh"):
        return redirect("inicio")

    return render(request, "prendasapp/login.html")


@require_POST
def login_web(request):
    try:
        datos = json.loads(request.body)
        username = datos.get("username")
        password = datos.get("password")

        if not username or not password:
            return JsonResponse(
                {"error": "Debes ingresar usuario y contraseña."}, status=400
            )

        usuario = authenticate(request, username=username, password=password)

        if usuario is None:
            return JsonResponse(
                {"error": "Usuario o contraseña incorrectos."}, status=401
            )

        if not usuario.is_active:
            return JsonResponse({"error": "La cuenta está desactivada."}, status=403)

        refresh = RefreshToken.for_user(usuario)

        request.session.flush()
        request.session["access"] = str(refresh.access_token)
        request.session["refresh"] = str(refresh)
        request.session["usuario"] = usuario.username
        request.session.set_expiry(1800)  # 30 minutos

        return JsonResponse(
            {
                "mensaje": "Inicio de sesión correcto",
                "usuario": usuario.username,
            }
        )

    except json.JSONDecodeError:
        return JsonResponse({"error": "Solicitud JSON inválida."}, status=400)


@require_POST
def logout_vista(request):
    refresh = request.session.get("refresh")

    if refresh:
        try:
            token = RefreshToken(refresh)
            token.blacklist()
        except (TokenError, AttributeError):
            pass

    request.session.flush()
    return JsonResponse({"mensaje": "Sesión cerrada correctamente"})


class LoginApiView(APIView):
    """Endpoint opcional para clientes externos (Postman/Mobile) que pidan JWT directo."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        username = request.data.get("username")
        password = request.data.get("password")

        usuario = authenticate(username=username, password=password)
        if usuario is not None and usuario.is_active:
            refresh = RefreshToken.for_user(usuario)
            return Response(
                {
                    "mensaje": "Autenticación correcta",
                    "usuario": usuario.username,
                    "access": str(refresh.access_token),
                    "refresh": str(refresh),
                },
                status=status.HTTP_200_OK,
            )

        return Response(
            {"error": "Usuario o contraseña incorrectos."},
            status=status.HTTP_401_UNAUTHORIZED,
        )


# =====================================================
# CERRAR SESION
# =====================================================


@require_POST
def cerrar_sesion(request):
    refresh = request.session.get("refresh")

    if refresh:
        try:
            token = RefreshToken(refresh)
            token.blacklist()
        except (TokenError, AttributeError):
            pass

    # Destruir la sesión Django.
    request.session.flush()

    return JsonResponse({"mensaje": "Sesión cerrada correctamente"})


# =====================================================
# VISTAS HTML PROTEGIDAS
# =====================================================


@sesion_web_requerida
def inicio(request):
    return render(request, "prendasapp/inicio.html")


@sesion_web_requerida
def crear_prenda(request):
    return render(request, "prendasapp/crear.html")


@sesion_web_requerida
def detalle_prenda(request, id):
    prenda = get_object_or_404(Prenda, id=id)
    return render(request, "prendasapp/detalle.html", {"prenda": prenda})


@sesion_web_requerida
def editar_prenda(request, id):
    prenda = get_object_or_404(Prenda, id=id)
    return render(request, "prendasapp/editar.html", {"prenda": prenda})


@sesion_web_requerida
def eliminar_prenda(request, id):
    prenda = get_object_or_404(Prenda, id=id)
    return render(request, "prendasapp/eliminar.html", {"prenda": prenda})


# =====================================================
# API REST - PRENDAS (JWT BEARER Y JWT DESDE SESIÓN WEB)
# =====================================================


class PrendaApiView(APIView):
    authentication_classes = [JWTAuthentication, SessionJWTAuthentication]
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    # GET: listar todas las prendas
    def get(self, request):
        prendas = Prenda.objects.all().order_by("-id")
        datos = [prenda_a_dict(p) for p in prendas]
        return Response(datos, status=status.HTTP_200_OK)

    # POST: crear una nueva prenda
    def post(self, request):
        nombre = request.data.get("nombre")
        descripcion = request.data.get("descripcion")
        imagen = request.FILES.get("imagen")
        disponible = a_booleano(request.data.get("disponible", False))

        errores = validar_prenda(
            nombre, descripcion, imagen, imagen_obligatoria=True
        )
        if errores:
            return Response(
                {"errores": errores}, status=status.HTTP_400_BAD_REQUEST
            )

        prenda = Prenda.objects.create(
            nombre=nombre.strip(),
            descripcion=descripcion.strip(),
            imagen=imagen,
            disponible=disponible,
        )

        return Response(
            {
                "mensaje": "Prenda creada correctamente",
                "prenda": prenda_a_dict(prenda),
            },
            status=status.HTTP_201_CREATED,
        )


class PrendaDetalleApiView(APIView):
    authentication_classes = [JWTAuthentication, SessionJWTAuthentication]
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    # GET: consultar prenda por ID
    def get(self, request, id):
        prenda = get_object_or_404(Prenda, id=id)
        return Response(prenda_a_dict(prenda), status=status.HTTP_200_OK)

    # PUT: actualizar prenda completa (permite mantener imagen actual si no se envía una nueva)
    def put(self, request, id):
        prenda = get_object_or_404(Prenda, id=id)

        nombre = request.data.get("nombre")
        descripcion = request.data.get("descripcion")
        imagen = request.FILES.get("imagen")

        if nombre is None or descripcion is None:
            return Response(
                {
                    "errores": [
                        "Debes enviar los campos obligatorios: nombre y descripcion."
                    ]
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        errores = validar_prenda(
            nombre, descripcion, imagen, imagen_obligatoria=False
        )
        if errores:
            return Response(
                {"errores": errores}, status=status.HTTP_400_BAD_REQUEST
            )

        prenda.nombre = nombre.strip()
        prenda.descripcion = descripcion.strip()

        if "disponible" in request.data:
            prenda.disponible = a_booleano(request.data.get("disponible"))

        if imagen:
            prenda.imagen = imagen

        prenda.save()

        return Response(
            {
                "mensaje": "Prenda actualizada correctamente",
                "prenda": prenda_a_dict(prenda),
            },
            status=status.HTTP_200_OK,
        )

    # DELETE: eliminar prenda por ID
    def delete(self, request, id):
        prenda = get_object_or_404(Prenda, id=id)
        prenda.delete()
        return Response(
            {"mensaje": "Prenda eliminada correctamente"},
            status=status.HTTP_200_OK,
        )