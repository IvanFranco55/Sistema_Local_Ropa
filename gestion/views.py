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
from django.views.decorators.csrf import csrf_exempt
# Importamos los modelos y forms
from .models import Producto, Venta, DetalleVenta, Gasto, Pago, CategoriaGasto, CategoriaProducto, Cliente, Consignacion, Producto,ConfiguracionLocal, Sucursal
from .forms import ProductoForm, GastoForm, CategoriaForm
from django import forms
def es_admin(user):
    return user.is_superuser

@login_required
def vender(request):
    # 1. Obtenemos el ID de la sucursal desde la sesión
    sucursal_id = request.session.get('sucursal_id')
    
    # 2. Si por algún motivo no hay sucursal (ej: borraron cookies), 
    # lo mandamos de vuelta a elegir sucursal
    if not sucursal_id:
        return redirect('seleccionar_sucursal')
    
    # 3. FILTRO CRUCIAL: Solo productos de ESTA sucursal
    productos = Producto.objects.filter(
        sucursal_id=sucursal_id, 
        activo=True
    ).order_by('nombre')
    
    context = {
        'productos': productos,
        # Pasamos el objeto sucursal por si querés mostrar el nombre en el HTML
        'sucursal_actual': Sucursal.objects.get(id=sucursal_id)
    }
    return render(request, 'gestion/vender.html', context)
@csrf_exempt
@login_required
def procesar_venta(request):
    sucursal_id = request.session.get('sucursal_id')
    if not sucursal_id:
        return JsonResponse({'status': 'error', 'mensaje': 'Sesión de sucursal expirada.'})

    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            metodo = data['metodo_pago']
            total_base = decimal.Decimal(str(data['total']))
            
            total_final = total_base
            if 'Tarjeta' in metodo:
                total_final = total_base * decimal.Decimal('1.15')

            es_fiado = (metodo == 'Cuenta Corriente')
            cliente_id = data.get('cliente_id')
            
            cliente_obj = None
            nombre_cliente = data.get('cliente', '') 
            if cliente_id:
                cliente_obj = Cliente.objects.get(id=cliente_id)
                nombre_cliente = cliente_obj.nombre

            nueva_venta = Venta.objects.create(
                sucursal_id=sucursal_id, # <--- ASIGNADO
                total=total_final,
                metodo_pago=metodo,
                cliente=nombre_cliente, 
                es_deuda=es_fiado,
                monto_pagado=0 if es_fiado else total_final
            )

            if es_fiado and cliente_obj:
                cliente_obj.saldo_deudora += total_final
                cliente_obj.save()

            for item in data['carrito']:
                producto = Producto.objects.get(id=item['id'])
                cantidad = decimal.Decimal(str(item['cantidad']))
                
                if producto.stock_actual < cantidad:
                    return JsonResponse({'status': 'error', 'mensaje': f'Stock insuficiente para {producto.nombre}'})

                DetalleVenta.objects.create(
                    venta=nueva_venta,
                    producto=producto,
                    cantidad=cantidad,
                    precio_historico=decimal.Decimal(str(item['precio'])),
                    subtotal=decimal.Decimal(str(item['subtotal']))
                )
                
                producto.stock_actual -= cantidad
                producto.save()

            return JsonResponse({'status': 'success', 'message': '¡Venta realizada!', 'ticket_id': nueva_venta.id})
        except Exception as e:
            return JsonResponse({'status': 'error', 'mensaje': str(e)})
        
@login_required
def historial_ventas(request):
    sucursal_id = request.session.get('sucursal_id')
    busqueda = request.GET.get('q')
    fecha_get = request.GET.get('fecha')

    if fecha_get:
        try:
            fecha_filtro = datetime.strptime(fecha_get, '%Y-%m-%d').date()
        except ValueError:
            fecha_filtro = timezone.now().date()
    else:
        fecha_filtro = timezone.now().date()

    ventas = Venta.objects.filter(sucursal_id=sucursal_id)
    
    if busqueda:
        ventas = ventas.filter(id=busqueda)
        titulo_pantalla = f"Resultado Ticket #{busqueda}"
    else:
        ventas = ventas.filter(fecha__date=fecha_filtro).order_by('-fecha')
        titulo_pantalla = f"Movimientos del {fecha_filtro.strftime('%d/%m/%Y')}"
    
    ventas_validas = ventas.filter(anulada=False)
    pagos_recibidos = Pago.objects.filter(venta__sucursal_id=sucursal_id, fecha__date=fecha_filtro, venta__anulada=False).order_by('-fecha')
    
    # --- DESGLOSE DE INGRESOS REALES (NETOS SIN RECARGO) ---
    ingreso_efectivo = ventas_validas.filter(metodo_pago='Efectivo').aggregate(Sum('total'))['total__sum'] or 0
    ingreso_transf = ventas_validas.filter(metodo_pago='Transferencia').aggregate(Sum('total'))['total__sum'] or 0
    
    # Calculamos el neto de tarjetas
    debito_bruto = ventas_validas.filter(metodo_pago='Tarjeta Débito').aggregate(Sum('total'))['total__sum'] or 0
    credito_bruto = ventas_validas.filter(metodo_pago='Tarjeta Crédito').aggregate(Sum('total'))['total__sum'] or 0
    
    ingreso_debito_neto = debito_bruto / decimal.Decimal('1.15')
    ingreso_credito_neto = credito_bruto / decimal.Decimal('1.15')
    
    ingreso_por_cobros = pagos_recibidos.aggregate(Sum('monto'))['monto__sum'] or 0

    # TOTAL CAJA REAL (Sumando los netos)
    total_dia_real = ingreso_efectivo + ingreso_transf + ingreso_debito_neto + ingreso_credito_neto + ingreso_por_cobros
    
    total_fiado_generado = ventas_validas.filter(metodo_pago='Cuenta Corriente').aggregate(Sum('total'))['total__sum'] or 0

    context = {
        'ventas': ventas,
        'pagos_recibidos': pagos_recibidos,
        'total_efectivo': ingreso_efectivo,
        'total_transferencia': ingreso_transf,
        'total_debito': ingreso_debito_neto.quantize(decimal.Decimal('0.01')),
        'total_credito': ingreso_credito_neto.quantize(decimal.Decimal('0.01')),
        'total_cobros': ingreso_por_cobros,
        'total_dia_real': total_dia_real.quantize(decimal.Decimal('0.01')), 
        'total_fiado_generado': total_fiado_generado, 
        'titulo_pantalla': titulo_pantalla,
        'fecha_seleccionada': fecha_filtro,
    }
    return render(request, 'gestion/historial.html', context)

# --- SECCIÓN STOCK (ABM) ---
@login_required
def listar_stock(request):
    sucursal_id = request.session.get('sucursal_id')
    busqueda = request.GET.get('q')
    ver_inactivos = request.GET.get('ver_inactivos')
    
    # Filtramos por sucursal siempre
    productos = Producto.objects.filter(sucursal_id=sucursal_id)
    if not ver_inactivos:
        productos = productos.filter(activo=True)

    if busqueda:
        productos = productos.filter(Q(nombre__icontains=busqueda) | Q(codigo_barras__icontains=busqueda))

    if request.method == 'POST':
        form = ProductoForm(request.POST)
        if form.is_valid():
            producto = form.save(commit=False)
            producto.sucursal_id = sucursal_id # <--- ASIGNADO
            producto.save()
            return redirect('stock')
    else:
        form = ProductoForm()

    context = {'productos': productos.order_by('nombre'), 'form': form, 'busqueda': busqueda, 'ver_inactivos': ver_inactivos}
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
        # 1. Devolvemos el stock (Solo si no es servicio)
        for detalle in venta.detalles.all():
            if not detalle.producto.es_servicio:
                detalle.producto.stock_actual += detalle.cantidad
                detalle.producto.save()
        
        # 2. Marcamos como anulada
        venta.anulada = True
        venta.save()
        
        # 3. Opcional: Si querés borrar los pagos asociados a esta venta (para limpiar deudas)
        # venta.pagos.all().delete() 

        messages.success(request, f"Ticket #{venta.id} anulado. El dinero se descontó de la caja y el stock volvió.")
        
    return redirect('historial')

@login_required
@user_passes_test(es_admin)
def balance_general(request):
    sucursal_id = request.session.get('sucursal_id')
    hoy = timezone.now()
    filtro = request.GET.get('filtro', 'mes')
    fecha_custom = request.GET.get('fecha')
    
    ventas_qs = Venta.objects.filter(sucursal_id=sucursal_id, anulada=False)
    gastos_qs = Gasto.objects.filter(sucursal_id=sucursal_id)
    pagos_qs = Pago.objects.filter(venta__sucursal_id=sucursal_id, venta__anulada=False)

    if fecha_custom:
        fecha_obj = datetime.strptime(fecha_custom, '%Y-%m-%d').date()
        ventas_qs = ventas_qs.filter(fecha__date=fecha_obj)
        gastos_qs = gastos_qs.filter(fecha=fecha_obj)
        pagos_qs = pagos_qs.filter(fecha__date=fecha_obj)
        titulo_periodo = f"Balance del {fecha_obj.strftime('%d/%m/%Y')}"
    else:
        if filtro == 'dia':
            ventas_qs = ventas_qs.filter(fecha__date=hoy.date())
            gastos_qs = gastos_qs.filter(fecha=hoy.date())
            pagos_qs = pagos_qs.filter(fecha__date=hoy.date())
            titulo_periodo = "Hoy"
        elif filtro == 'semana':
            inicio = hoy - timedelta(days=hoy.weekday())
            ventas_qs = ventas_qs.filter(fecha__date__gte=inicio.date())
            gastos_qs = gastos_qs.filter(fecha__gte=inicio.date())
            pagos_qs = pagos_qs.filter(fecha__date__gte=inicio.date())
            titulo_periodo = "Semana Actual"
        elif filtro == 'anio':
            ventas_qs = ventas_qs.filter(fecha__year=hoy.year)
            gastos_qs = gastos_qs.filter(fecha__year=hoy.year)
            pagos_qs = pagos_qs.filter(fecha__year=hoy.year)
            titulo_periodo = f"Año {hoy.year}"
        else:
            ventas_qs = ventas_qs.filter(fecha__year=hoy.year, fecha__month=hoy.month)
            gastos_qs = gastos_qs.filter(fecha__year=hoy.year, fecha__month=hoy.month)
            pagos_qs = pagos_qs.filter(fecha__year=hoy.year, fecha__month=hoy.month)
            titulo_periodo = "Este Mes"

    # --- CÁLCULOS (DESCONTANDO RECARGO 15% DE TARJETAS) ---
    ingresos_directos = 0
    ventas_sin_fiado = ventas_qs.exclude(metodo_pago='Cuenta Corriente')
    
    for v in ventas_sin_fiado:
        if 'Tarjeta' in v.metodo_pago:
            # Dividimos por 1.15 para obtener el precio base antes del recargo
            ingresos_directos += v.total / decimal.Decimal('1.15')
        else:
            ingresos_directos += v.total

    ingresos_cobros = pagos_qs.aggregate(Sum('monto'))['monto__sum'] or 0
    fiado_total = ventas_qs.filter(metodo_pago='Cuenta Corriente').aggregate(Sum('total'))['total__sum'] or 0
    
    total_egresos = gastos_qs.aggregate(Sum('monto'))['monto__sum'] or 0
    total_ingresos_reales = ingresos_directos + ingresos_cobros
    
    context = {
        'total_ingresos': total_ingresos_reales.quantize(decimal.Decimal('0.01')),
        'total_egresos': total_egresos,
        'balance': (total_ingresos_reales - total_egresos).quantize(decimal.Decimal('0.01')),
        'fiado_generado': fiado_total,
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
    sucursal_id = request.session.get('sucursal_id')
    if request.method == 'POST':
        form = GastoForm(request.POST)
        if form.is_valid():
            gasto = form.save(commit=False)
            gasto.sucursal_id = sucursal_id # <--- ASIGNADO
            gasto.save()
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
    # Traer solo deudas NO anuladas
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

from django.shortcuts import render, redirect
from .forms import CategoriaProductoForm
from django.contrib import messages

def nueva_categoria(request):
    if request.method == 'POST':
        form = CategoriaProductoForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "¡Categoría creada con éxito!")
            return redirect('stock') # O a donde quieras volver
    else:
        form = CategoriaProductoForm()
    
    return render(request, 'gestion/nueva_categoria.html', {'form': form})

@login_required
def lista_clientes(request):
    sucursal_id = request.session.get('sucursal_id')
    if request.method == 'POST':
        nombre = request.POST.get('nombre')
        telefono = request.POST.get('telefono')
        if nombre:
            Cliente.objects.create(nombre=nombre, telefono=telefono, sucursal_id=sucursal_id) # <--- ASIGNADO
            messages.success(request, f"Cliente {nombre} registrado.")
            return redirect('lista_clientes')

    clientes = Cliente.objects.filter(sucursal_id=sucursal_id).order_by('nombre')
    return render(request, 'gestion/clientes.html', {'clientes': clientes})

@login_required
def detalle_cliente(request, cliente_id):
    cliente = get_object_or_404(Cliente, id=cliente_id)
    
    # Lógica para cobrar deuda desde la ficha
    if request.method == 'POST':
        monto = decimal.Decimal(request.POST.get('monto_pago', 0))
        if monto > 0:
            cliente.saldo_deudora -= monto
            cliente.save()
            messages.success(request, f"Se registró un pago de ${monto} para {cliente.nombre}")
            return redirect('detalle_cliente', cliente_id=cliente.id)

    en_prueba = cliente.consignaciones.filter(estado='PENDIENTE')
    historial = cliente.consignaciones.exclude(estado='PENDIENTE').order_by('-fecha_retiro')[:10]
    
    return render(request, 'gestion/detalle_cliente.html', {
        'cliente': cliente,
        'en_prueba': en_prueba,
        'historial': historial
    })

@csrf_exempt
@login_required
def api_procesar_consignacion(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            cliente = get_object_or_404(Cliente, id=data['cliente_id'])
            
            for item in data['carrito']:
                producto = Producto.objects.get(id=item['id'])
                cantidad_total = int(item['cantidad'])
                
                # CREAMOS REGISTROS INDIVIDUALES
                for _ in range(cantidad_total):
                    Consignacion.objects.create(
                        cliente=cliente,
                        producto=producto,
                        cantidad=1,
                        estado='PENDIENTE'
                    )
                # IMPORTANTE: NO restamos stock acá manualmente. 
                # El modelo 'Consignacion' ya lo hace solito en su función save().
                    
            return JsonResponse({'status': 'success', 'message': f'Se entregaron las prendas a {cliente.nombre}.'})
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)})
        
def buscar_clientes_json(request):
    query = request.GET.get('q', '')
    # Buscamos clientes que coincidan con el nombre
    clientes = Cliente.objects.filter(nombre__icontains=query)[:5]
    data = [
        {
            'id': c.id, 
            'nombre': c.nombre, 
            'saldo': float(c.saldo_deudora)
        } for c in clientes
    ]
    return JsonResponse(data, safe=False)

@login_required
def procesar_consignacion(request, consignacion_id, accion):
    consignacion = get_object_or_404(Consignacion, id=consignacion_id)
    producto = consignacion.producto
    sucursal_id = request.session.get('sucursal_id')
    
    if accion == 'comprar':
        metodo = request.POST.get('metodo_pago')
        if not metodo:
            messages.error(request, "Debes seleccionar un método de pago.")
            return redirect('detalle_cliente', cliente_id=consignacion.cliente.id)

        # 1. Marcamos como comprado
        consignacion.estado = 'COMPRADO'
        consignacion.save()
        
        # 2. Lógica de Recargos (15% para tarjetas como en procesar_venta)
        total_base = producto.precio_venta * consignacion.cantidad
        total_final = total_base
        if 'Tarjeta' in metodo:
            total_final = total_base * decimal.Decimal('1.15')

        es_fiado = (metodo == 'Cuenta Corriente')

        # 3. CREAMOS LA VENTA REAL
        nueva_venta = Venta.objects.create(
            sucursal_id=sucursal_id,
            total=total_final,
            metodo_pago=metodo,
            cliente=consignacion.cliente.nombre,
            es_deuda=es_fiado,
            monto_pagado=0 if es_fiado else total_final
        )
        
        DetalleVenta.objects.create(
            venta=nueva_venta,
            producto=producto,
            cantidad=consignacion.cantidad,
            precio_historico=producto.precio_venta,
            subtotal=total_final
        )

        # 4. Si es fiado, sube la deuda del cliente. Si no, se registra el Pago.
        if es_fiado:
            consignacion.cliente.saldo_deudora += total_final
            consignacion.cliente.save()
        else:
            Pago.objects.create(
                venta=nueva_venta,
                monto=total_final
            )
        
        messages.success(request, f"Venta registrada como {metodo}. ¡Impacto en finanzas correcto!")
    
    elif accion == 'devolver':
        consignacion.estado = 'DEVUELTO'
        consignacion.save()
        producto.stock_actual += consignacion.cantidad
        producto.save()
        messages.info(request, "Prenda devuelta al stock.")
        
    return redirect('detalle_cliente', cliente_id=consignacion.cliente.id)

@login_required
def configurar_perfil(request):
    config, created = ConfiguracionLocal.objects.get_or_create(id=1)
    if request.method == 'POST':
        nombre = request.POST.get('nombre_local')
        logo = request.FILES.get('logo')
        
        config.nombre_local = nombre
        if logo:
            config.logo = logo
        config.save()
        messages.success(request, "Perfil actualizado con éxito.")
        return redirect('vender')
        
    return render(request, 'gestion/configuracion.html', {'config': config})

@csrf_exempt
@login_required
def actualizar_logo_ajax(request):
    if request.method == 'POST' and request.FILES.get('logo'):
        config, _ = ConfiguracionLocal.objects.get_or_create(id=1)
        config.logo = request.FILES['logo']
        config.save()
        return JsonResponse({'status': 'success', 'logo_url': config.logo.url})
    return JsonResponse({'status': 'error'}, status=400)

def seleccionar_sucursal(request):
    sucursales = Sucursal.objects.all()
    if request.method == 'POST':
        sucursal_id = request.POST.get('sucursal_id')
        # Guardamos la elección en la sesión del navegador
        request.session['sucursal_id'] = sucursal_id
        return redirect('vender')
    return render(request, 'gestion/seleccionar_sucursal.html', {'sucursales': sucursales})

@login_required
def eliminar_cliente(request, cliente_id):
    cliente = get_object_or_404(Cliente, id=cliente_id)
    nombre = cliente.nombre
    try:
        cliente.delete()
        messages.success(request, f"El cliente '{nombre}' fue eliminado.")
    except ProtectedError:
        messages.error(request, f"No se puede eliminar a '{nombre}' porque tiene historial de ventas o consignaciones.")
    return redirect('lista_clientes')

@login_required
def devolucion_rapida(request):
    sucursal_id = request.session.get('sucursal_id')
    if request.method == 'POST':
        producto_id = request.POST.get('producto_id')
        cantidad = int(request.POST.get('cantidad', 1))
        tipo_devolucion = request.POST.get('tipo') 
        
        producto = get_object_or_404(Producto, id=producto_id, sucursal_id=sucursal_id)
        producto.stock_actual += cantidad
        producto.save()
        
        if tipo_devolucion == 'efectivo':
            Gasto.objects.create(
                sucursal_id=sucursal_id,
                monto=producto.precio_venta * cantidad,
                descripcion=f"Devolución dinero: {producto.nombre}",
                categoria=CategoriaGasto.objects.get_or_create(nombre="Devoluciones")[0]
            )
        
        messages.success(request, f"Stock restaurado para {producto.nombre}")
        return redirect('stock')
    
    productos = Producto.objects.filter(sucursal_id=sucursal_id, activo=True)
    return render(request, 'gestion/devolucion.html', {'productos': productos})