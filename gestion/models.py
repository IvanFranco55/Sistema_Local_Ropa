from django.db import models
from django.utils import timezone

# --- 0. CATEGORIAS DE PRODUCTOS (Opcional pero muy útil en ferretería) ---
class CategoriaProducto(models.Model):
    nombre = models.CharField(max_length=100)
    
    def __str__(self):
        return self.nombre

# --- 1. PRODUCTOS (Tu Stock) ---
class Producto(models.Model):
    # Opciones para que el ticket salga prolijo (ej: "2 Metros de Cable")
    UNIDADES = [
        ('UNIDAD', 'Unidad (pz)'),
        ('KG', 'Kilogramos'),
        ('GR', 'Gramos'),
        ('M', 'Metros'),
        ('L', 'Litros'),
        ('CAJA', 'Caja'),
        ('BOLSA', 'Bolsa'),
    ]

    nombre = models.CharField(max_length=200)
    codigo_barras = models.CharField(
        max_length=100, 
        blank=True, 
        null=True, 
        help_text="Opcional: Para usar lector de código"
    )
    
    # Relación con categoría (Ej: Electricidad, Plomería, Herramientas)
    categoria = models.ForeignKey(CategoriaProducto, on_delete=models.SET_NULL, null=True, blank=True)

    # Precios
    precio_costo = models.DecimalField(max_digits=12, decimal_places=2, default=0) 
    precio_venta = models.DecimalField(max_digits=12, decimal_places=2)
    
    # STOCK (El cambio clave: Decimales)
    # Usamos 3 decimales por si vendés 0.005 kg (5 gramos) de algo muy liviano
    stock_actual = models.DecimalField(max_digits=10, decimal_places=3, default=0)
    stock_minimo = models.DecimalField(max_digits=10, decimal_places=3, default=5, verbose_name="Alerta Stock Mínimo")
    
    unidad_medida = models.CharField(max_length=10, choices=UNIDADES, default='UNIDAD')

    # Configuración
    controlar_stock = models.BooleanField(default=True, verbose_name="¿Controlar Stock?")
    es_servicio = models.BooleanField(default=False, verbose_name="Es Servicio (Fotocopias/Fletes)")
    activo = models.BooleanField(default=True) 

    def __str__(self):
        return f"{self.nombre} ({self.stock_actual} {self.unidad_medida})"

    # Helper para saber si hay que reponer
    @property
    def bajo_stock(self):
        # Si es servicio o no controlamos stock, nunca está bajo
        if self.es_servicio or not self.controlar_stock:
            return False
        return self.stock_actual <= self.stock_minimo


# --- 2. VENTAS (Ingresos) ---
class Venta(models.Model):
    METODOS = [
        ('Efectivo', 'Efectivo'),
        ('Transferencia', 'Transferencia'),
        ('Tarjeta Crédito', 'Tarjeta Crédito (+15%)'),
        ('Tarjeta Débito', 'Tarjeta Débito (+15%)'),
        ('Cuenta Corriente', 'Cuenta Corriente (Fiado)'),
    ]
    fecha = models.DateTimeField(auto_now_add=True)
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    metodo_pago = models.CharField(max_length=50, choices=METODOS, default='Efectivo')
    
    cliente = models.CharField(max_length=100, blank=True, null=True, verbose_name="Nombre del Cliente")
    es_deuda = models.BooleanField(default=False)
    
    monto_pagado = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    anulada = models.BooleanField(default=False)

    def __str__(self):
        return f"Ticket #{self.id} - ${self.total}"

    @property
    def saldo_pendiente(self):
        return self.total - self.monto_pagado


# --- PAGOS PARCIALES (Para cuando pagan la cuenta corriente) ---
class Pago(models.Model):
    venta = models.ForeignKey(Venta, related_name='pagos', on_delete=models.CASCADE)
    fecha = models.DateTimeField(auto_now_add=True)
    monto = models.DecimalField(max_digits=12, decimal_places=2)
    
    def __str__(self):
        return f"Pago ${self.monto} - Ticket #{self.venta.id}"


class DetalleVenta(models.Model):
    venta = models.ForeignKey(Venta, related_name='detalles', on_delete=models.CASCADE)
    producto = models.ForeignKey(Producto, on_delete=models.PROTECT)
    
    # CAMBIO IMPORTANTE: Cantidad ahora es Decimal (para 1.5 metros)
    cantidad = models.DecimalField(max_digits=10, decimal_places=3, default=1)
    
    precio_historico = models.DecimalField(max_digits=12, decimal_places=2)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)

    def save(self, *args, **kwargs):
        # Calculamos subtotal automáticamente antes de guardar
        self.subtotal = self.cantidad * self.precio_historico
        super().save(*args, **kwargs)


# --- 3. FINANZAS (Egresos y Categorías) ---

class CategoriaGasto(models.Model):
    nombre = models.CharField(max_length=50, unique=True)
    es_fijo = models.BooleanField(default=False) 
    
    def __str__(self):
        return f"{self.nombre} ({'Fijo' if self.es_fijo else 'Variable'})"

class Gasto(models.Model):
    categoria = models.ForeignKey(CategoriaGasto, on_delete=models.PROTECT, related_name='gastos')
    descripcion = models.CharField(max_length=200)
    monto = models.DecimalField(max_digits=12, decimal_places=2)
    fecha = models.DateField(default=timezone.now)

    def __str__(self):
        return f"${self.monto} - {self.descripcion}"