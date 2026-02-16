from django.db import models
from django.utils import timezone

# --- 0. SUCURSALES ---
class Sucursal(models.Model):
    nombre = models.CharField(max_length=100, unique=True)
    direccion = models.CharField(max_length=200, blank=True, null=True)
    telefono = models.CharField(max_length=50, blank=True, null=True)
    activo = models.BooleanField(default=True)

    def __str__(self):
        return self.nombre

# --- 1. CATEGORIAS ---
class CategoriaProducto(models.Model):
    nombre = models.CharField(max_length=100)
    
    def __str__(self):
        return self.nombre

# --- 2. PRODUCTOS ---
class Producto(models.Model):
    sucursal = models.ForeignKey(Sucursal, on_delete=models.CASCADE, related_name='productos')
    nombre = models.CharField(max_length=200)
    codigo_barras = models.CharField(max_length=100, blank=True, null=True)
    talle = models.CharField(max_length=10, default='U')
    categoria = models.ForeignKey(CategoriaProducto, on_delete=models.SET_NULL, null=True, blank=True)
    precio_costo = models.DecimalField(max_digits=12, decimal_places=2, default=0) 
    precio_venta = models.DecimalField(max_digits=12, decimal_places=2)
    stock_actual = models.IntegerField(default=0)
    stock_minimo = models.IntegerField(default=3)
    controlar_stock = models.BooleanField(default=True)
    activo = models.BooleanField(default=True) 

    def __str__(self):
        return f"{self.nombre} (Talle: {self.talle}) - {self.sucursal.nombre}"

# --- 3. CLIENTES ---
class Cliente(models.Model):
    sucursal = models.ForeignKey(Sucursal, on_delete=models.CASCADE, related_name='clientes')
    nombre = models.CharField(max_length=100)
    telefono = models.CharField(max_length=20, blank=True)
    saldo_deudora = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    class Meta:
        unique_together = ('sucursal', 'nombre')

    def __str__(self):
        return f"{self.nombre} ({self.sucursal.nombre})"

# --- 4. VENTAS ---
class Venta(models.Model):
    METODOS = [
        ('Efectivo', 'Efectivo'),
        ('Transferencia', 'Transferencia'),
        ('Tarjeta Crédito', 'Tarjeta Crédito (+15%)'),
        ('Tarjeta Débito', 'Tarjeta Débito'),
        ('Cuenta Corriente', 'Cuenta Corriente (Fiado)'),
    ]
    sucursal = models.ForeignKey(Sucursal, on_delete=models.CASCADE, related_name='ventas')
    fecha = models.DateTimeField(auto_now_add=True)
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    metodo_pago = models.CharField(max_length=50, choices=METODOS, default='Efectivo')
    cliente = models.CharField(max_length=100, blank=True, null=True)
    es_deuda = models.BooleanField(default=False)
    monto_pagado = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    anulada = models.BooleanField(default=False)

    def __str__(self):
        return f"Ticket #{self.id} ({self.sucursal.nombre}) - ${self.total}"

class Pago(models.Model):
    venta = models.ForeignKey(Venta, related_name='pagos', on_delete=models.CASCADE)
    fecha = models.DateTimeField(auto_now_add=True)
    monto = models.DecimalField(max_digits=12, decimal_places=2)

class DetalleVenta(models.Model):
    venta = models.ForeignKey(Venta, related_name='detalles', on_delete=models.CASCADE)
    producto = models.ForeignKey(Producto, on_delete=models.PROTECT)
    cantidad = models.IntegerField(default=1) 
    precio_historico = models.DecimalField(max_digits=12, decimal_places=2)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)

    def save(self, *args, **kwargs):
        self.subtotal = self.cantidad * self.precio_historico
        super().save(*args, **kwargs)

# --- 5. FINANZAS ---
class CategoriaGasto(models.Model):
    nombre = models.CharField(max_length=50, unique=True)
    es_fijo = models.BooleanField(default=False) 
    
    def __str__(self):
        return self.nombre

class Gasto(models.Model):
    sucursal = models.ForeignKey(Sucursal, on_delete=models.CASCADE, related_name='gastos')
    categoria = models.ForeignKey(CategoriaGasto, on_delete=models.PROTECT)
    descripcion = models.CharField(max_length=200)
    monto = models.DecimalField(max_digits=12, decimal_places=2)
    fecha = models.DateField(default=timezone.now)

# --- 6. CONSIGNACIÓN ---
class Consignacion(models.Model):
    ESTADOS = [
        ('PENDIENTE', 'En poder del cliente'),
        ('DEVUELTO', 'Devuelto al stock'),
        ('COMPRADO', 'Venta confirmada'),
    ]
    cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE, related_name='consignaciones')
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE)
    cantidad = models.IntegerField(default=1)
    fecha_retiro = models.DateTimeField(auto_now_add=True)
    estado = models.CharField(max_length=20, choices=ESTADOS, default='PENDIENTE')

    def save(self, *args, **kwargs):
        if not self.pk and self.estado == 'PENDIENTE':
            self.producto.stock_actual -= self.cantidad
            self.producto.save()
        super().save(*args, **kwargs)

# --- 7. CONFIGURACIÓN ---
class ConfiguracionLocal(models.Model):
    sucursal = models.OneToOneField(Sucursal, on_delete=models.CASCADE, related_name='config', null=True, blank=True)
    nombre_local = models.CharField(max_length=100, default="LOCAL ROPA")
    logo = models.ImageField(upload_to='logos/', blank=True, null=True)

    def __str__(self):
        return f"Configuración de {self.sucursal.nombre if self.sucursal else 'Sin Sucursal'}"