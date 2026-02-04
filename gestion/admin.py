from django.contrib import admin
# AGREGAMOS CategoriaGasto AQUI:
from .models import Producto, Venta, DetalleVenta, Gasto, CategoriaGasto

# 1. Configuración para CATEGORÍAS (¡Esto es lo que te falta!)
@admin.register(CategoriaGasto)
class CategoriaGastoAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'es_fijo')
    search_fields = ('nombre',)

# 2. Configuración para PRODUCTOS
@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'talle', 'color', 'precio_venta', 'stock_actual', 'activo')
    list_filter = ('activo', 'talle')
    search_fields = ('nombre', 'color')
    list_editable = ('stock_actual', 'precio_venta', 'activo')

# 3. Configuración para GASTOS
@admin.register(Gasto)
class GastoAdmin(admin.ModelAdmin):
    # Agregué 'categoria' para que veas de qué es el gasto en la lista
    list_display = ('fecha', 'categoria', 'descripcion', 'monto') 
    list_filter = ('fecha', 'categoria') # Filtro lateral útil

# 4. VENTAS (Detalle Inline)
class DetalleInline(admin.TabularInline):
    model = DetalleVenta
    extra = 0
    # Opcional: Hacerlos solo lectura para que no manipulen ventas viejas por error
    # readonly_fields = ('producto', 'cantidad', 'precio_historico', 'subtotal')

@admin.register(Venta)
class VentaAdmin(admin.ModelAdmin):
    list_display = ('id', 'fecha', 'total', 'metodo_pago', 'anulada')
    list_filter = ('fecha', 'metodo_pago', 'anulada')
    inlines = [DetalleInline]