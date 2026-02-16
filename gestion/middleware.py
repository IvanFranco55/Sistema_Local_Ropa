from django.shortcuts import redirect
from django.urls import reverse

class SucursalRequiredMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Rutas que NO necesitan sucursal (para evitar bucles infinitos)
        exempt_urls = [
            reverse('seleccionar_sucursal'),
            reverse('admin:index'),
            '/logout/',
            '/media/',
        ]

        # Si el usuario está logueado pero no eligió sucursal, lo mandamos a elegir
        if request.user.is_authenticated:
            if not request.session.get('sucursal_id') and request.path not in exempt_urls:
                return redirect('seleccionar_sucursal')

        return self.get_response(request)