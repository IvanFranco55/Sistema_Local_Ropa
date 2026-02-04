from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.utils import timezone
from django.db.models import Sum, Q, ProtectedError
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
import json
import decimal
from datetime import timedelta, datetime

# Importamos los modelos y forms actualizados
from .models import Producto, Venta, DetalleVenta, Gasto, Pago, CategoriaGasto
from .forms import ProductoForm, GastoForm, CategoriaForm

def es_admin(user):
    return user.is_superuser

@login_required
def vender(request):
    productos = Producto.objects.filter(activo=True)
    context = {'productos': productos}
    return render(request, 'gestion/vender.html', context)

@csrf_exempt
@login_required
def procesar_venta(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            
            # --- VALIDACIÓN DE STOCK ---
            for item in data['carrito']:
                producto = Producto.objects.get(id=item['id'])
                if producto.controlar_stock and producto.stock_actual < decimal.Decimal(str(item['cantidad'])):
                    return JsonResponse({
                        'status': 'error', 
                        'mensaje': f'No hay suficiente stock de {producto.nombre}. Quedan {producto.stock_actual}.'
                    })

            # --- 1. Crear la Venta ---
            es_fiado = (data['metodo_pago'] == 'Cuenta Corriente')
            nueva_venta = Venta.objects.create(
                total=decimal.Decimal(str(data['total'])),
                metodo_pago=data['metodo_pago'],
                cliente=data.get('cliente', ''), 
                es_deuda=es_fiado
            )

            # --- 2. Guardar detalles y restar stock ---
            for item in data['carrito']:
                producto = Producto.objects.get(id=item['id'])
                
                cantidad = decimal.Decimal(str(item['cantidad']))
                precio = decimal.Decimal(str(item['precio']))
                subtotal = decimal.Decimal(str(item['subtotal']))

                DetalleVenta.objects.create(
                    venta=nueva_venta,
                    producto=producto,
                    cantidad=cantidad,
                    precio_historico=precio,
                    subtotal=subtotal
                )

                producto.stock_actual -= cantidad
                producto.save()

            return JsonResponse({'status': 'success', 'ticket_id': nueva_venta.id})

        except Exception as e:
            return JsonResponse({'status': 'error', 'mensaje': str(e)})
            
    return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido'})

@login_required
def historial_ventas(request):
    busqueda = request.GET.get('q')
    fecha_get = request.GET.get('fecha')

    if fecha_get:
        try:
            fecha_filtro = datetime.strptime(fecha_get, '%Y-%m-%d').date()
        except ValueError:
            fecha_filtro = timezone.now().date()
    else:
        fecha_filtro = timezone.now().date()

    if busqueda:
        ventas = Venta.objects.filter(id=busqueda)
        titulo_pantalla = f"Resultado Ticket #{busqueda}"
    else:
        ventas = Venta.objects.filter(fecha__date=fecha_filtro).order_by('-fecha')
        titulo_pantalla = f"Movimientos del {fecha_filtro.strftime('%d/%m/%Y')}"
    
    pagos_recibidos = Pago.objects.filter(fecha__date=fecha_filtro).order_by('-fecha')
    ventas_validas = ventas.filter(anulada=False)

    ingreso_efectivo = ventas_validas.filter(metodo_pago='Efectivo').aggregate(Sum('total'))['total__sum'] or 0
    ingreso_transf = ventas_validas.filter(metodo_pago='Transferencia').aggregate(Sum('total'))['total__sum'] or 0
    ingreso_credito = ventas_validas.filter(metodo_pago='Tarjeta Crédito').aggregate(Sum('total'))['total__sum'] or 0
    ingreso_debito = ventas_validas.filter(metodo_pago='Tarjeta Débito').aggregate(Sum('total'))['total__sum'] or 0
    ingreso_por_cobros = pagos_recibidos.aggregate(Sum('monto'))['monto__sum'] or 0

    total_dia = ingreso_efectivo + ingreso_transf + ingreso_credito + ingreso_debito + ingreso_por_cobros
    total_fiado_generado = ventas_validas.filter(metodo_pago='Cuenta Corriente').aggregate(Sum('total'))['total__sum'] or 0

    context = {
        'ventas': ventas,
        'pagos_recibidos': pagos_recibidos,
        'total_efectivo': ingreso_efectivo,
        'total_transferencia': ingreso_transf,
        'total_credito': ingreso_credito,
        'total_debito': ingreso_debito,
        'total_cobros': ingreso_por_cobros,
        'total_dia': total_dia,
        'total_fiado_generado': total_fiado_generado,
        'titulo_pantalla': titulo_pantalla,
        'fecha_seleccionada': fecha_filtro,
    }
    return render(request, 'gestion/historial.html', context)

# --- SECCIÓN STOCK (ABM) ---
@login_required
def listar_stock(request):
    busqueda = request.GET.get('q')
    ver_inactivos = request.GET.get('ver_inactivos')
    
    if ver_inactivos:
        productos = Producto.objects.all().order_by('nombre')
    else:
        productos = Producto.objects.filter(activo=True).order_by('nombre')

    if busqueda:
        # ACÁ ESTABA EL ERROR: Cambiamos 'color' por 'codigo_barras'
        productos = productos.filter(
            Q(nombre__icontains=busqueda) | 
            Q(codigo_barras__icontains=busqueda)
        )

    if request.method == 'POST':
        form = ProductoForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('stock')
    else:
        form = ProductoForm()

    context = {
        'productos': productos,
        'form': form,
        'busqueda': busqueda,
        'ver_inactivos': ver_inactivos
    }
    return render(request, 'gestion/stock.html', context)

@login_required
def editar_producto(request, id):
    producto = get_object_or_404(Producto, id=id)
    if request.method == 'POST':
        form = ProductoForm(request.POST, instance=producto)
        if form.is_valid():
            form.save()
            return redirect('stock')
    
    form = ProductoForm(instance=producto)
    return render(request, 'gestion/editar_producto.html', {'form': form, 'producto': producto})

@login_required
def eliminar_producto(request, id):
    producto = get_object_or_404(Producto, id=id)
    try:
        producto.delete()
        messages.success(request, f"El producto '{producto.nombre}' se eliminó definitivamente.")
    except ProtectedError:
        messages.error(request, f"No se puede eliminar '{producto.nombre}' porque tiene ventas asociadas.")
    return redirect('stock')

@login_required
def anular_venta(request, id):
    venta = get_object_or_404(Venta, id=id)
    if not venta.anulada:
        for detalle in venta.detalles.all():
            producto = detalle.producto
            producto.stock_actual += detalle.cantidad
            producto.save()
        messages.success(request, "Venta anulada y stock devuelto.")
        venta.anulada = True
        venta.save()
    return redirect('historial')

@login_required
@user_passes_test(es_admin)
def balance_general(request):
    hoy = timezone.now()
    filtro = request.GET.get('filtro', 'mes')
    fecha_custom = request.GET.get('fecha')
    
    ventas_qs = Venta.objects.none()
    gastos_qs = Gasto.objects.none()
    pagos_qs = Pago.objects.none()
    titulo_periodo = ""

    if fecha_custom:
        try:
            fecha_obj = datetime.strptime(fecha_custom, '%Y-%m-%d').date()
            ventas_qs = Venta.objects.filter(fecha__date=fecha_obj, anulada=False)
            gastos_qs = Gasto.objects.filter(fecha=fecha_obj)
            pagos_qs = Pago.objects.filter(fecha__date=fecha_obj)
            titulo_periodo = f"Balance del {fecha_obj.strftime('%d/%m/%Y')}"
            filtro = 'dia'
        except ValueError:
            fecha_custom = None 

    if not fecha_custom:
        if filtro == 'dia':
            ventas_qs = Venta.objects.filter(fecha__date=hoy.date(), anulada=False)
            gastos_qs = Gasto.objects.filter(fecha=hoy.date())
            pagos_qs = Pago.objects.filter(fecha__date=hoy.date())
            titulo_periodo = f"Hoy ({hoy.date().strftime('%d/%m')})"
        elif filtro == 'semana':
            inicio_semana = hoy - timedelta(days=hoy.weekday())
            ventas_qs = Venta.objects.filter(fecha__date__gte=inicio_semana.date(), anulada=False)
            gastos_qs = Gasto.objects.filter(fecha__gte=inicio_semana.date())
            pagos_qs = Pago.objects.filter(fecha__date__gte=inicio_semana.date())
            titulo_periodo = "Esta Semana"
        elif filtro == 'anio':
            ventas_qs = Venta.objects.filter(fecha__year=hoy.year, anulada=False)
            gastos_qs = Gasto.objects.filter(fecha__year=hoy.year)
            pagos_qs = Pago.objects.filter(fecha__year=hoy.year)
            titulo_periodo = f"Año {hoy.year}"
        else: 
            ventas_qs = Venta.objects.filter(fecha__year=hoy.year, fecha__month=hoy.month, anulada=False)
            gastos_qs = Gasto.objects.filter(fecha__year=hoy.year, fecha__month=hoy.month)
            pagos_qs = Pago.objects.filter(fecha__year=hoy.year, fecha__month=hoy.month)
            titulo_periodo = "Este Mes"

    ingresos_directos = ventas_qs.exclude(metodo_pago='Cuenta Corriente').aggregate(Sum('total'))['total__sum'] or 0
    ingresos_por_cobros = pagos_qs.aggregate(Sum('monto'))['monto__sum'] or 0
    total_ingresos = ingresos_directos + ingresos_por_cobros
    total_egresos = gastos_qs.aggregate(Sum('monto'))['monto__sum'] or 0
    balance = total_ingresos - total_egresos
    fiado_generado = ventas_qs.filter(metodo_pago='Cuenta Corriente').aggregate(Sum('total'))['total__sum'] or 0

    context = {
        'total_ingresos': total_ingresos,
        'total_egresos': total_egresos,
        'balance': balance,
        'fiado_generado': fiado_generado,
        'titulo_periodo': titulo_periodo,
        'filtro_actual': filtro,
        'fecha_seleccionada': fecha_custom,
        'ventas_list': ventas_qs.order_by('-fecha'), 
        'gastos_list': gastos_qs.order_by('-fecha'),
        'pagos_list': pagos_qs.order_by('-fecha')
    }
    return render(request, 'gestion/balance.html', context)

@login_required
@user_passes_test(es_admin)
def listar_gastos(request):
    hoy = timezone.now()
    try:
        mes = int(request.GET.get('mes', hoy.month))
        anio = int(request.GET.get('anio', hoy.year))
    except ValueError:
        mes = hoy.month
        anio = hoy.year

    gastos = Gasto.objects.filter(fecha__month=mes, fecha__year=anio).order_by('-fecha')
    total_mes = gastos.aggregate(Sum('monto'))['monto__sum'] or 0

    context = {'gastos': gastos, 'total_mes': total_mes, 'mes_actual': mes, 'anio_actual': anio}
    return render(request, 'gestion/gastos_lista.html', context)

@login_required
@user_passes_test(es_admin)
def crear_gasto(request):
    if request.method == 'POST':
        form = GastoForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('listar_gastos')
    else:
        form = GastoForm(initial={'fecha': timezone.now().date()})
    return render(request, 'gestion/gasto_form.html', {'form': form, 'titulo': 'Nuevo Gasto'})

@login_required
@user_passes_test(es_admin)
def editar_gasto(request, id):
    gasto = get_object_or_404(Gasto, id=id)
    if request.method == 'POST':
        form = GastoForm(request.POST, instance=gasto)
        if form.is_valid():
            form.save()
            return redirect('listar_gastos')
    else:
        form = GastoForm(instance=gasto)
    return render(request, 'gestion/gasto_form.html', {'form': form, 'titulo': 'Editar Gasto'})

@login_required
@user_passes_test(es_admin)
def eliminar_gasto(request, id):
    gasto = get_object_or_404(Gasto, id=id)
    gasto.delete()
    return redirect('listar_gastos')

@login_required
def lista_deudores(request):
    todas_las_deudas = Venta.objects.filter(es_deuda=True, anulada=False).order_by('-fecha')
    clientes_agrupados = {}

    for venta in todas_las_deudas:
        if venta.saldo_pendiente <= 0:
            continue
        nombre_cliente = venta.cliente.strip().title() if venta.cliente else "Desconocido"

        if nombre_cliente not in clientes_agrupados:
            clientes_agrupados[nombre_cliente] = {'nombre': nombre_cliente, 'total_deuda': 0, 'tickets': []}
        
        clientes_agrupados[nombre_cliente]['total_deuda'] += venta.saldo_pendiente
        clientes_agrupados[nombre_cliente]['tickets'].append(venta)

    if request.method == 'POST':
        venta_id = request.POST.get('venta_id')
        monto = decimal.Decimal(request.POST.get('monto'))
        venta = get_object_or_404(Venta, id=venta_id)
        
        Pago.objects.create(venta=venta, monto=monto)
        venta.monto_pagado += monto
        venta.save()
        messages.success(request, f"¡Pago registrado para {venta.cliente}!")
        return redirect('deudores')

    context = {'clientes': clientes_agrupados.values()}
    return render(request, 'gestion/deudores.html', context)