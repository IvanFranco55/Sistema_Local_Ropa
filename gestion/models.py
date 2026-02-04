from django.db import models
from django.utils import timezone

# --- 1. PRODUCTOS (Tu Stock) ---
class Producto(models.Model):
    nombre = models.CharField(max_length=100)
    talle = models.CharField(max_length=10)
    color = models.CharField(max_length=50)
    precio_costo = models.DecimalField(max_digits=10, decimal_places=2) 
    precio_venta = models.DecimalField(max_digits=10, decimal_places=2)
    stock_actual = models.IntegerField(default=0)
    controlar_stock = models.BooleanField(default=True, verbose_name="Controlar Stock Estricto")
    activo = models.BooleanField(default=True) 

    def __str__(self):
        return f"{self.nombre} {self.color} ({self.talle})"

# --- 2. VENTAS (Ingresos) ---
class Venta(models.Model):
    METODOS = [
        ('Efectivo', 'Efectivo'),
        ('Transferencia', 'Transferencia'),
        ('Tarjeta Crédito', 'Tarjeta Crédito (+15%)'), # NUEVO
        ('Tarjeta Débito', 'Tarjeta Débito (+15%)'),   # NUEVO
        ('Cuenta Corriente', 'Cuenta Corriente (Fiado)'),
    ]
    fecha = models.DateTimeField(auto_now_add=True)
    total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    metodo_pago = models.CharField(max_length=50, choices=METODOS, default='Efectivo')
    
    cliente = models.CharField(max_length=100, blank=True, null=True, verbose_name="Nombre del Cliente")
    es_deuda = models.BooleanField(default=False)
    
    # NUEVO CAMPO: Para saber cuánto ya pagó de esa venta
    monto_pagado = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    anulada = models.BooleanField(default=False)

    def __str__(self):
        return f"Ticket #{self.id} - ${self.total}"

    # Propiedad para saber cuánto debe todavía (Total - Pagado)
    @property
    def saldo_pendiente(self):
        return self.total - self.monto_pagado

# --- NUEVA TABLA: PAGOS PARCIALES ---
class Pago(models.Model):
    venta = models.ForeignKey(Venta, related_name='pagos', on_delete=models.CASCADE)
    fecha = models.DateTimeField(auto_now_add=True)
    monto = models.DecimalField(max_digits=10, decimal_places=2)
    
    def __str__(self):
        return f"Pago ${self.monto} - Ticket #{self.venta.id}"

class DetalleVenta(models.Model):
    venta = models.ForeignKey(Venta, related_name='detalles', on_delete=models.CASCADE)
    producto = models.ForeignKey(Producto, on_delete=models.PROTECT)
    cantidad = models.IntegerField(default=1)
    precio_historico = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)

# --- 3. FINANZAS (Egresos y Categorías) ---

# Primero definimos la categoría para poder usarla en Gasto
class CategoriaGasto(models.Model):
    nombre = models.CharField(max_length=50, unique=True)
    es_fijo = models.BooleanField(default=False) 
    
    def __str__(self):
        return f"{self.nombre} ({'Fijo' if self.es_fijo else 'Variable'})"

class Gasto(models.Model):
    # ACÁ ESTABA EL DETALLE: Agregamos la relación con Categoría
    categoria = models.ForeignKey(CategoriaGasto, on_delete=models.PROTECT, related_name='gastos')
    descripcion = models.CharField(max_length=200)
    monto = models.DecimalField(max_digits=10, decimal_places=2)
    fecha = models.DateField(default=timezone.now)

    def __str__(self):
        return f"${self.monto} - {self.descripcion}"