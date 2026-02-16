from django.contrib import admin
from .models import (
    Sucursal, CategoriaProducto, Producto, Cliente, 
    Venta, DetalleVenta, CategoriaGasto, Gasto, ConfiguracionLocal
)

# --- Sucursales ---
@admin.register(Sucursal)
class SucursalAdmin(admin.ModelAdmin):
    list_display = ('id', 'nombre', 'activo')
    list_editable = ('nombre', 'activo')

# --- Categorías ---
@admin.register(CategoriaProducto)
class CategoriaProductoAdmin(admin.ModelAdmin):
    list_display = ('id', 'nombre')

@admin.register(CategoriaGasto)
class CategoriaGastoAdmin(admin.ModelAdmin):
    list_display = ('id', 'nombre', 'es_fijo')

# --- Productos ---
@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'sucursal', 'talle', 'precio_venta', 'stock_actual', 'activo')
    list_filter = ('sucursal', 'categoria', 'activo')
    search_fields = ('nombre', 'codigo_barras')

# --- Ventas ---
class DetalleInline(admin.TabularInline):
    model = DetalleVenta
    extra = 0

@admin.register(Venta)
class VentaAdmin(admin.ModelAdmin):
    list_display = ('id', 'sucursal', 'fecha', 'total', 'metodo_pago', 'anulada')
    list_filter = ('sucursal', 'metodo_pago', 'anulada')
    inlines = [DetalleInline]

# --- Clientes ---
@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'sucursal', 'saldo_deudora')

# --- Configuración ---
@admin.register(ConfiguracionLocal)
class ConfiguracionLocalAdmin(admin.ModelAdmin):
    list_display = ('sucursal', 'nombre_local')