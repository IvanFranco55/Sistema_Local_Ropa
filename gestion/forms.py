from django import forms
from .models import Producto, Gasto, CategoriaGasto, CategoriaProducto

class ProductoForm(forms.ModelForm):
    class Meta:
        model = Producto
        # FIJATE QUE ACA NO ESTAN TALLE NI COLOR
        fields = [
            'nombre', 
            'codigo_barras', 
            'categoria', 
            'precio_costo', 
            'precio_venta', 
            'stock_actual', 
            'unidad_medida', 
            'stock_minimo', 
            'controlar_stock', 
            'es_servicio'
        ]
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: Martillo Bola'}),
            'codigo_barras': forms.TextInput(attrs={'class': 'form-control', 'autofocus': 'true'}),
            'categoria': forms.Select(attrs={'class': 'form-select'}),
            'precio_costo': forms.NumberInput(attrs={'class': 'form-control'}),
            'precio_venta': forms.NumberInput(attrs={'class': 'form-control'}),
            'stock_actual': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.001'}),
            'unidad_medida': forms.Select(attrs={'class': 'form-select'}),
            'stock_minimo': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.001'}),
            'controlar_stock': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'es_servicio': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

class GastoForm(forms.ModelForm):
    class Meta:
        model = Gasto
        fields = ['fecha', 'descripcion', 'monto', 'categoria']
        widgets = {
            'fecha': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'descripcion': forms.TextInput(attrs={'class': 'form-control'}),
            'monto': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'categoria': forms.Select(attrs={'class': 'form-select'}),
        }

class CategoriaForm(forms.ModelForm):
    class Meta:
        model = CategoriaGasto
        fields = ['nombre', 'es_fijo']
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control'}),
            'es_fijo': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }