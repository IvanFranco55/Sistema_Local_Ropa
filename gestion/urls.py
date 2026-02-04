from django.urls import path
from . import views
from django.contrib.auth import views as auth_views

urlpatterns = [
    path('', views.vender, name='vender'),
    path('historial/', views.historial_ventas, name='historial'),
    path('api/procesar_venta/', views.procesar_venta, name='procesar_venta'),
    path('stock/', views.listar_stock, name='stock'),
    path('stock/editar/<int:id>/', views.editar_producto, name='editar_producto'),
    path('stock/eliminar/<int:id>/', views.eliminar_producto, name='eliminar_producto'),
    path('anular/<int:id>/', views.anular_venta, name='anular_venta'),
    path('finanzas/balance', views.balance_general, name='balance_general'),

    # --- GASTOS ---
    path('finanzas/gastos/', views.listar_gastos, name='listar_gastos'),
    path('finanzas/gastos/nuevo/', views.crear_gasto, name='crear_gasto'),
    path('finanzas/gastos/editar/<int:id>/', views.editar_gasto, name='editar_gasto'),
    path('finanzas/gastos/eliminar/<int:id>/', views.eliminar_gasto, name='eliminar_gasto'),

    path('accounts/login/', auth_views.LoginView.as_view(template_name='registration/login.html'), name='login'),
    path('accounts/logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('deudores/', views.lista_deudores, name='deudores'), 
]