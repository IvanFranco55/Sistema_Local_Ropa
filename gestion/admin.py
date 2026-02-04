from django.contrib import admin
from .models import Producto, Venta, DetalleVenta, Gasto, CategoriaGasto, CategoriaProducto

# Categorías
@admin.register(CategoriaGasto)
class CategoriaGastoAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'es_fijo')

@admin.register(CategoriaProducto)
class CategoriaProductoAdmin(admin.ModelAdmin):
    list_display = ('nombre',)

# Productos
@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    # ACÁ ESTABA EL ERROR: Saqué talle y color, puse codigo_barras y unidad
    list_display = ('nombre', 'codigo_barras', 'precio_venta', 'stock_actual', 'unidad_medida', 'activo')
    list_filter = ('activo', 'categoria', 'unidad_medida')
    search_fields = ('nombre', 'codigo_barras')
    list_editable = ('stock_actual', 'precio_venta', 'activo')

# Ventas
class DetalleInline(admin.TabularInline):
    model = DetalleVenta
    extra = 0

@admin.register(Venta)
class VentaAdmin(admin.ModelAdmin):
    list_display = ('id', 'fecha', 'total', 'metodo_pago', 'anulada')
    list_filter = ('fecha', 'metodo_pago', 'anulada')
    inlines = [DetalleInline]

# Gastos
@admin.register(Gasto)
class GastoAdmin(admin.ModelAdmin):
    list_display = ('fecha', 'categoria', 'descripcion', 'monto')
    list_filter = ('fecha', 'categoria')