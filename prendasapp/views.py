import secrets

from django.conf import settings
from django.contrib.auth import authenticate
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone

from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from .decoradores import sesion_requerida
from .models import Prenda, Sesion


def validar_prenda(nombre, descripcion, imagen=None, imagen_obligatoria=False):
    errores = []
    nombre = (nombre or '').strip()
    descripcion = (descripcion or '').strip()

    if not nombre:
        errores.append('La prenda no puede estar sin nombre.')
    elif len(nombre) < 3:
        errores.append('El mínimo son 3 caracteres.')
    elif len(nombre) > 100:
        errores.append('El nombre no puede superar los 100 caracteres.')

    if not descripcion:
        errores.append('La descripción es obligatoria.')
    elif len(descripcion) < 5:
        errores.append('Debe tener un mínimo de 5 caracteres.')

    if imagen_obligatoria and not imagen:
        errores.append('La imagen es obligatoria.')
    elif imagen and not imagen.content_type.startswith('image/'):
        errores.append('Solo se puede subir una imagen como archivo.')

    return errores


def prenda_a_dict(prenda):
    return {
        'id': prenda.id,
        'nombre': prenda.nombre,
        'descripcion': prenda.descripcion,
        'imagen': str(prenda.imagen) if prenda.imagen else None,
        'disponible': prenda.disponible
    }


def a_booleano(valor):
    if isinstance(valor, bool):
        return valor
    return str(valor).lower() in ('true', '1', 'on', 'si', 'sí')



@sesion_requerida
def inicio(request):
    prendas = Prenda.objects.all()
    return render(request, 'prendasapp/inicio.html', {
        'prendas': prendas
    })


@sesion_requerida
def crear_prenda(request):
    if request.method == 'POST':
        nombre = request.POST.get('nombre', '')
        descripcion = request.POST.get('descripcion', '')
        disponible = 'disponible' in request.POST
        imagen = request.FILES.get('imagen')

        errores = validar_prenda(nombre, descripcion, imagen, imagen_obligatoria=True)
        if errores:
            return render(request, 'prendasapp/crear.html', {
                'errores': errores,
                'datos': request.POST
            })

        Prenda.objects.create(
            nombre=nombre.strip(),
            descripcion=descripcion.strip(),
            disponible=disponible,
            imagen=imagen
        )
        return redirect('inicio')
    return render(request, 'prendasapp/crear.html')


@sesion_requerida
def detalle_prenda(request, id):
    prenda = get_object_or_404(Prenda, id=id)
    return render(request, 'prendasapp/detalle.html', {
        'prenda': prenda
    })


@sesion_requerida
def editar_prenda(request, id):
    prenda = get_object_or_404(Prenda, id=id)
    if request.method == 'POST':
        nombre = request.POST.get('nombre', '')
        descripcion = request.POST.get('descripcion', '')
        imagen = request.FILES.get('imagen')

        errores = validar_prenda(nombre, descripcion, imagen)
        if errores:
            prenda.nombre = nombre
            prenda.descripcion = descripcion
            prenda.disponible = 'disponible' in request.POST
            return render(request, 'prendasapp/editar.html', {
                'prenda': prenda,
                'errores': errores
            })

        prenda.nombre = nombre.strip()
        prenda.descripcion = descripcion.strip()
        prenda.disponible = 'disponible' in request.POST
        if imagen:
            prenda.imagen = imagen
        prenda.save()
        return redirect('inicio')
    return render(request, 'prendasapp/editar.html', {
        'prenda': prenda
    })


@sesion_requerida
def eliminar_prenda(request, id):
    prenda = get_object_or_404(Prenda, id=id)
    if request.method == 'POST':
        prenda.delete()
        return redirect('inicio')
    return render(request, 'prendasapp/eliminar.html', {
        'prenda': prenda
    })


def login_pagina(request):
    sesion_id = request.COOKIES.get('sesion_id')
    if sesion_id and Sesion.objects.filter(
            session_id=sesion_id, revocada=False, expira__gt=timezone.now()).exists():
        return redirect('inicio')
    return render(request, 'prendasapp/login.html')


def logout_vista(request):
    sesion_id = request.COOKIES.get('sesion_id')
    if sesion_id:
        Sesion.objects.filter(session_id=sesion_id).update(revocada=True)
    respuesta = redirect('login_pagina')
    respuesta.delete_cookie('sesion_id')
    respuesta.delete_cookie('refresh_token', path='/api/')
    return respuesta




class LoginApiView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        username = request.data.get('username')
        password = request.data.get('password')
        usuario = authenticate(username=username, password=password)

        if usuario is None:
            return Response({'error': 'Usuario o contraseña incorrectos'},
                            status=status.HTTP_401_UNAUTHORIZED)

        refresh = RefreshToken.for_user(usuario)
        duracion = settings.SIMPLE_JWT['REFRESH_TOKEN_LIFETIME']

        sesion = Sesion.objects.create(
            usuario=usuario,
            session_id=secrets.token_urlsafe(32),
            refresh_jti=str(refresh['jti']),
            expira=timezone.now() + duracion,
            ip=request.META.get('REMOTE_ADDR'),
            user_agent=request.META.get('HTTP_USER_AGENT', '')[:255],
        )

        respuesta = Response({
            'mensaje': 'Autenticación correcta',
            'usuario': usuario.username,
            'access': str(refresh.access_token),
            'refresh': str(refresh),
        }, status=status.HTTP_200_OK)

        max_age = int(duracion.total_seconds())
        respuesta.set_cookie('sesion_id', sesion.session_id,
                             max_age=max_age, httponly=True, samesite='Lax')
        respuesta.set_cookie('refresh_token', str(refresh),
                             max_age=max_age, httponly=True, samesite='Lax', path='/api/')
        return respuesta


class RefreshApiView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        token = request.data.get('refresh') or request.COOKIES.get('refresh_token')
        if not token:
            return Response({'error': 'Refresh token ausente.'},
                            status=status.HTTP_401_UNAUTHORIZED)
        try:
            refresh = RefreshToken(token)   # valida firma, vencimiento y blacklist
        except TokenError:
            return Response({'error': 'Refresh token inválido o vencido.'},
                            status=status.HTTP_401_UNAUTHORIZED)

        sesion = Sesion.objects.filter(refresh_jti=str(refresh['jti'])).first()
        if sesion is None or not sesion.esta_vigente():
            return Response({'error': 'La sesión fue cerrada o expiró.'},
                            status=status.HTTP_401_UNAUTHORIZED)

        return Response({'access': str(refresh.access_token)},
                        status=status.HTTP_200_OK)


class LogoutApiView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        token = request.data.get('refresh') or request.COOKIES.get('refresh_token')
        sesion = None

        if token:
            try:
                refresh = RefreshToken(token)
                sesion = Sesion.objects.filter(refresh_jti=str(refresh['jti'])).first()
                refresh.blacklist()   # el refresh token ya no sirve
            except TokenError:
                pass

        if sesion is None and request.COOKIES.get('sesion_id'):
            sesion = Sesion.objects.filter(session_id=request.COOKIES['sesion_id']).first()

        if sesion:
            sesion.revocada = True
            sesion.save(update_fields=['revocada'])

        respuesta = Response({'mensaje': 'Sesión cerrada y revocada correctamente.'},
                             status=status.HTTP_200_OK)
        respuesta.delete_cookie('sesion_id')
        respuesta.delete_cookie('refresh_token', path='/api/')
        return respuesta


class PrendaApiView(APIView):

    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    
    def get(self, request):
        datos = [prenda_a_dict(p) for p in Prenda.objects.all()]
        return Response(datos, status=status.HTTP_200_OK)

    
    def post(self, request):
        nombre = request.data.get('nombre')
        descripcion = request.data.get('descripcion')
        imagen = request.FILES.get('imagen')
        disponible = a_booleano(request.data.get('disponible', False))

        errores = validar_prenda(nombre, descripcion, imagen)
        if not imagen:
            errores.append('La imagen es obligatoria.')
        if errores:
            return Response({'errores': errores},
                            status=status.HTTP_400_BAD_REQUEST)

        prenda = Prenda.objects.create(
            nombre=nombre.strip(),
            descripcion=descripcion.strip(),
            imagen=imagen,
            disponible=disponible
        )
        return Response({
            'mensaje': 'Prenda creada correctamente',
            'prenda': prenda_a_dict(prenda)
        }, status=status.HTTP_201_CREATED)


class PrendaDetalleApiView(APIView):

    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def obtener(self, id):
        try:
            return Prenda.objects.get(id=id)
        except Prenda.DoesNotExist:
            return None

    
    def get(self, request, id):
        prenda = self.obtener(id)
        if prenda is None:
            return Response({'error': 'La prenda no existe.'},
                            status=status.HTTP_404_NOT_FOUND)
        return Response(prenda_a_dict(prenda), status=status.HTTP_200_OK)

    
    def put(self, request, id):
        prenda = self.obtener(id)
        if prenda is None:
            return Response({'error': 'La prenda no existe.'},
                            status=status.HTTP_404_NOT_FOUND)

        nombre = request.data.get('nombre')
        descripcion = request.data.get('descripcion')
        imagen = request.FILES.get('imagen')

        errores = validar_prenda(nombre, descripcion, imagen)
        if errores:
            return Response({'errores': errores},
                            status=status.HTTP_400_BAD_REQUEST)

        prenda.nombre = nombre.strip()
        prenda.descripcion = descripcion.strip()
        if 'disponible' in request.data:
            prenda.disponible = a_booleano(request.data.get('disponible'))
        if imagen:
            prenda.imagen = imagen
        prenda.save()

        return Response({
            'mensaje': 'Prenda actualizada correctamente',
            'prenda': prenda_a_dict(prenda)
        }, status=status.HTTP_200_OK)

    def patch(self, request, id):
        prenda = self.obtener(id)
        if prenda is None:
            return Response({'error': 'La prenda no existe.'},
                            status=status.HTTP_404_NOT_FOUND)

        nombre = request.data.get('nombre', prenda.nombre)
        descripcion = request.data.get('descripcion', prenda.descripcion)
        imagen = request.FILES.get('imagen')

        errores = validar_prenda(nombre, descripcion, imagen)
        if errores:
            return Response({'errores': errores},
                            status=status.HTTP_400_BAD_REQUEST)

        prenda.nombre = nombre.strip()
        prenda.descripcion = descripcion.strip()
        if 'disponible' in request.data:
            prenda.disponible = a_booleano(request.data.get('disponible'))
        if imagen:
            prenda.imagen = imagen
        prenda.save()
        return Response({
            'mensaje': 'Prenda actualizada parcialmente',
            'prenda': prenda_a_dict(prenda)
        }, status=status.HTTP_200_OK)

    
    def delete(self, request, id):
        prenda = self.obtener(id)
        if prenda is None:
            return Response({'error': 'La prenda no existe.'},
                            status=status.HTTP_404_NOT_FOUND)
        prenda.delete()
        return Response({'mensaje': 'Prenda eliminada correctamente'},
                        status=status.HTTP_200_OK)