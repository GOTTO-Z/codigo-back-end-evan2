from django.urls import path
from . import views
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

urlpatterns = [
    path('', views.login_pagina, name='login_pagina'),
    path('logout/', views.logout_vista, name='logout'),
    path("web/login/", views.login_web, name="login_web"),
    path("web/logout/", views.cerrar_sesion, name="cerrar_sesion"),
    
    path('prendas/', views.inicio, name='inicio'),
    path('api/prendas/', views.PrendaApiView.as_view(), name='api_prendas'),
    path('api/prendas/<int:id>/', views.PrendaDetalleApiView.as_view(), name='api_prenda_detalle'),

    path('crear/', views.crear_prenda, name='crear_prenda'),
    path('detalle/<int:id>/', views.detalle_prenda, name='detalle_prenda'),
    path('editar/<int:id>/', views.editar_prenda, name='editar_prenda'),
    path('eliminar/<int:id>/', views.eliminar_prenda, name='eliminar_prenda'),

    # API REST - TAREAS
    path("api/prenda/", views.PrendaApiView.as_view(), name="api_prendas"),
    path(
        "api/prendas/<int:id>/",
        views.PrendaDetalleApiView.as_view(),
        name="api_prenda_detalle",
    ),

    path('api/login/', views.LoginApiView.as_view(), name='login_api'),
    # JWT - GENERAR Y RENOVAR TOKENS
    path("api/token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("api/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
]