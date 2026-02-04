from django.shortcuts import render
from .models import Producto, Venta, Gasto
import json
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from .models import Producto, Venta, DetalleVenta, Pago
from django.utils import timezone
from django.db.models import Sum
from django.shortcuts import render, redirect, get_object_or_404
from .forms import ProductoForm, GastoForm, CategoriaForm
from datetime import timedelta, datetime
from django.contrib.auth.decorators import user_passes_test
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db.models import ProtectedError
from django.contrib import messages
from django.db.models import Q # Asegurate de importar Q arriba
import decimal
# Función que define quién es "Jefe"
def es_admin(user):
    return user.is_superuser

@login_required
def vender(request):
    # Traemos todos los productos activos para mostrarlos en el buscador
    productos = Producto.objects.filter(activo=True)
    
    context = {
        'productos': productos
    }
    return render(request, 'gestion/vender.html', context)


@csrf_exempt # Esto permite recibir datos desde JS sin bloqueo simple
@login_required
def procesar_venta(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body) # Recibimos los datos del JS
            
            # --- NUEVO: Validar Stock ANTES de crear la venta ---
            # Si un producto tiene control estricto y falta stock, cancelamos todo acá.
            for item in data['carrito']:
                producto = Producto.objects.get(id=item['id'])
                
                # LA LÓGICA DEL INTERRUPTOR:
                # Solo damos error SI tiene "controlar_stock=True" Y no alcanza la cantidad.
                if producto.controlar_stock and producto.stock_actual < item['cantidad']:
                    return JsonResponse({
                        'status': 'error', 
                        'mensaje': f'No hay suficiente stock de {producto.nombre}. Quedan {producto.stock_actual}.'
                    })

            # --- 1. Crear la Venta (El Ticket) ---
            # Verificamos si es deuda (Fiado)
            es_fiado = (data['metodo_pago'] == 'Cuenta Corriente')
            
            nueva_venta = Venta.objects.create(
                total=data['total'],
                metodo_pago=data['metodo_pago'],
                # Guardamos el cliente si viene en los datos, si no, queda vacío
                cliente=data.get('cliente', ''), 
                es_deuda=es_fiado
            )

            # --- 2. Guardar cada producto y restar stock ---
            for item in data['carrito']:
                producto = Producto.objects.get(id=item['id'])
                
                DetalleVenta.objects.create(
                    venta=nueva_venta,
                    producto=producto,
                    cantidad=item['cantidad'],
                    precio_historico=item['precio'],
                    subtotal=item['subtotal']
                )

                # Restamos el stock (ahora permite negativos si controlar_stock es False)
                producto.stock_actual -= item['cantidad']
                producto.save()

            # --- 3. Responder con éxito ---
            return JsonResponse({
                'status': 'success', 
                'ticket_id': nueva_venta.id
            })

        except Exception as e:
            return JsonResponse({'status': 'error', 'mensaje': str(e)})
            
    return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido'})

@login_required
def historial_ventas(request):
    busqueda = request.GET.get('q')
    fecha_get = request.GET.get('fecha')

    # 1. Definir fecha
    if fecha_get:
        try:
            fecha_filtro = datetime.strptime(fecha_get, '%Y-%m-%d').date()
        except ValueError:
            fecha_filtro = timezone.now().date()
    else:
        fecha_filtro = timezone.now().date()

    # 2. Búsqueda de Tickets (Ventas generadas hoy)
    if busqueda:
        ventas = Venta.objects.filter(id=busqueda)
        titulo_pantalla = f"Resultado Ticket #{busqueda}"
    else:
        ventas = Venta.objects.filter(fecha__date=fecha_filtro).order_by('-fecha')
        titulo_pantalla = f"Movimientos del {fecha_filtro.strftime('%d/%m/%Y')}"
    
    # 3. Búsqueda de PAGOS (Plata de deudas que entró hoy)
    # Buscamos pagos hechos en esta fecha, aunque el ticket sea viejo
    pagos_recibidos = Pago.objects.filter(fecha__date=fecha_filtro).order_by('-fecha')

    # --- CALCULADORA REAL (CAJA) ---
    ventas_validas = ventas.filter(anulada=False)

    # Dinero directo de ventas (excluyendo Fiado)
    ingreso_efectivo = ventas_validas.filter(metodo_pago='Efectivo').aggregate(Sum('total'))['total__sum'] or 0
    ingreso_transf = ventas_validas.filter(metodo_pago='Transferencia').aggregate(Sum('total'))['total__sum'] or 0
    ingreso_credito = ventas_validas.filter(metodo_pago='Tarjeta Crédito').aggregate(Sum('total'))['total__sum'] or 0
    ingreso_debito = ventas_validas.filter(metodo_pago='Tarjeta Débito').aggregate(Sum('total'))['total__sum'] or 0

    # Dinero que entró por cobro de deudas (Pagos)
    ingreso_por_cobros = pagos_recibidos.aggregate(Sum('monto'))['monto__sum'] or 0

    # TOTAL REAL EN CAJA HOY
    total_dia = ingreso_efectivo + ingreso_transf + ingreso_credito + ingreso_debito + ingreso_por_cobros

    # Total vendido fiado (Dato estadístico, no suma a la caja hoy)
    total_fiado_generado = ventas_validas.filter(metodo_pago='Cuenta Corriente').aggregate(Sum('total'))['total__sum'] or 0

    context = {
        'ventas': ventas,
        'pagos_recibidos': pagos_recibidos, # <--- Enviamos la lista de cobros al HTML
        'total_efectivo': ingreso_efectivo,
        'total_transferencia': ingreso_transf,
        'total_credito': ingreso_credito,
        'total_debito': ingreso_debito,
        'total_cobros': ingreso_por_cobros, # <--- Nuevo dato
        'total_dia': total_dia,             # <--- Ahora refleja la PLATA REAL
        'total_fiado_generado': total_fiado_generado,
        'titulo_pantalla': titulo_pantalla,
        'fecha_seleccionada': fecha_filtro,
    }
    return render(request, 'gestion/historial.html', context)

# --- SECCIÓN STOCK (ABM) ---

# gestion/views.py
@login_required
@login_required
def listar_stock(request):
    busqueda = request.GET.get('q')
    ver_inactivos = request.GET.get('ver_inactivos') # Capturamos si marcó el checkbox
    
    # 1. Definimos la base: ¿Quiere ver todo o solo activos?
    if ver_inactivos:
        productos = Producto.objects.all().order_by('nombre')
    else:
        productos = Producto.objects.filter(activo=True).order_by('nombre')

    # 2. Si busca algo, filtramos sobre la base que elegimos arriba
    if busqueda:
        productos = productos.filter(
            Q(nombre__icontains=busqueda) | 
            Q(color__icontains=busqueda)
        )

    # ... Lógica del formulario (igual que antes) ...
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
        'ver_inactivos': ver_inactivos # Pasamos el dato para marcar el checkbox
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
    
    # Si es GET, mostramos el form con los datos cargados
    # (Para simplificar, usaremos una vista separada o un modal, 
    # por ahora hagamos una vista simple para editar)
    form = ProductoForm(instance=producto)
    return render(request, 'gestion/editar_producto.html', {'form': form, 'producto': producto})
@login_required
def eliminar_producto(request, id):
    producto = get_object_or_404(Producto, id=id)
    
    try:
        # Intentamos el BORRADO FÍSICO (Desaparece de la base de datos)
        producto.delete()
        messages.success(request, f"El producto '{producto.nombre}' se eliminó definitivamente.")
        
    except ProtectedError:
        # Si entra acá, es porque el producto YA SE VENDIÓ alguna vez.
        # Si lo borráramos, romperíamos los tickets de venta viejos.
        messages.error(request, f"No se puede eliminar '{producto.nombre}' porque tiene ventas registradas. Si lo borras, descuadras la caja. Solo puedes desactivarlo en Editar.")

    return redirect('stock')
@login_required
def anular_venta(request, id):
    venta = get_object_or_404(Venta, id=id)
    
    if not venta.anulada:
        # 1. Devolvemos el stock
        for detalle in venta.detalles.all():
            producto = detalle.producto
            producto.stock_actual += detalle.cantidad
            producto.save()

        messages.success(request, "La devolución se realizó correctamente y el stock fue actualizado.")
        
        # 2. Marcamos como anulada
        venta.anulada = True
        venta.save()
        
    return redirect('historial')

# Asegurate de tener este import arriba: from datetime import datetime
@login_required
@user_passes_test(es_admin)
def balance_general(request):
    hoy = timezone.now()
    filtro = request.GET.get('filtro', 'mes')
    fecha_custom = request.GET.get('fecha')
    
    # 1. Definimos las consultas base (QuerySets) vacías
    ventas_qs = Venta.objects.none()
    gastos_qs = Gasto.objects.none()
    pagos_qs = Pago.objects.none() # <--- NUEVO: Para sumar los cobros de deudas
    titulo_periodo = ""

    # 2. APLICAMOS LOS FILTROS DE FECHA A LAS 3 TABLAS (Ventas, Gastos, Pagos)
    
    # CASO A: Fecha Calendario Específica
    if fecha_custom:
        try:
            fecha_obj = datetime.strptime(fecha_custom, '%Y-%m-%d').date()
            # Filtramos todo por esa fecha
            ventas_qs = Venta.objects.filter(fecha__date=fecha_obj, anulada=False)
            gastos_qs = Gasto.objects.filter(fecha=fecha_obj)
            pagos_qs = Pago.objects.filter(fecha__date=fecha_obj)
            
            titulo_periodo = f"Balance del {fecha_obj.strftime('%d/%m/%Y')}"
            filtro = 'dia'
        except ValueError:
            fecha_custom = None 

    # CASO B: Filtros de Botones (Día, Semana, Mes, Año)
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

        else: # Default: MES ACTUAL
            ventas_qs = Venta.objects.filter(fecha__year=hoy.year, fecha__month=hoy.month, anulada=False)
            gastos_qs = Gasto.objects.filter(fecha__year=hoy.year, fecha__month=hoy.month)
            pagos_qs = Pago.objects.filter(fecha__year=hoy.year, fecha__month=hoy.month)
            
            # --- ARREGLO PARA QUE DIGA ENERO, FEBRERO, ETC. ---
            nombres_meses = {
                1: 'Enero', 2: 'Febrero', 3: 'Marzo', 4: 'Abril',
                5: 'Mayo', 6: 'Junio', 7: 'Julio', 8: 'Agosto',
                9: 'Septiembre', 10: 'Octubre', 11: 'Noviembre', 12: 'Diciembre'
            }
            nombre_mes = nombres_meses[hoy.month]
            titulo_periodo = f"Mes de {nombre_mes}"

    # --- 3. CÁLCULO DE LA CAJA REAL (LA PARTE IMPORTANTE) ---

    # A. Sumamos ventas que NO sean fiado (Efectivo, Transf, Tarjetas)
    ingresos_directos = ventas_qs.exclude(metodo_pago='Cuenta Corriente').aggregate(Sum('total'))['total__sum'] or 0
    
    # B. Sumamos la plata que entró por cobro de deudas (Pagos parciales)
    ingresos_por_cobros = pagos_qs.aggregate(Sum('monto'))['monto__sum'] or 0

    # TOTAL INGRESOS REALES = Lo que vendiste cobrado + Lo que recuperaste de deuda
    total_ingresos = ingresos_directos + ingresos_por_cobros

    # Egresos (Gastos)
    total_egresos = gastos_qs.aggregate(Sum('monto'))['monto__sum'] or 0

    # Balance Final
    balance = total_ingresos - total_egresos

    # (Opcional) Calculamos cuánto fiado generamos (Plata que NO entró) para mostrarlo aparte
    fiado_generado = ventas_qs.filter(metodo_pago='Cuenta Corriente').aggregate(Sum('total'))['total__sum'] or 0

    context = {
        'total_ingresos': total_ingresos, # Ahora esto es PLATA REAL
        'total_egresos': total_egresos,
        'balance': balance,
        'fiado_generado': fiado_generado, # Dato curioso para ver cuánto fiamos
        'titulo_periodo': titulo_periodo,
        'filtro_actual': filtro,
        'fecha_seleccionada': fecha_custom,
        
        # Listados para las tablas de abajo
        'ventas_list': ventas_qs.order_by('-fecha'), 
        'gastos_list': gastos_qs.order_by('-fecha'),
        'pagos_list': pagos_qs.order_by('-fecha') # Pasamos la lista de cobros también
    }

    return render(request, 'gestion/balance.html', context)
@login_required
@user_passes_test(es_admin)
def listar_gastos(request):
    hoy = timezone.now()
    
    # 1. Obtenemos los parámetros (o usamos HOY por defecto)
    try:
        mes = int(request.GET.get('mes', hoy.month))
        anio = int(request.GET.get('anio', hoy.year))
    except ValueError:
        mes = hoy.month
        anio = hoy.year

    # 2. Filtramos por ese Mes y Año
    gastos = Gasto.objects.filter(fecha__month=mes, fecha__year=anio).order_by('-fecha')
    
    # 3. Calculamos el total de ESE mes (Dato útil para mostrar arriba de la tabla)
    total_mes = gastos.aggregate(Sum('monto'))['monto__sum'] or 0

    context = {
        'gastos': gastos,
        'total_mes': total_mes,
        'mes_actual': mes,
        'anio_actual': anio,
    }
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
        # Iniciamos con la fecha de hoy por comodidad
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
    # 1. Traemos todas las ventas que sean deuda y no estén anuladas
    todas_las_deudas = Venta.objects.filter(es_deuda=True, anulada=False).order_by('-fecha')
    
    # 2. LOGICA DE AGRUPACIÓN (Diccionario de Python)
    # Vamos a convertir la lista de tickets en una lista de Clientes Únicos
    clientes_agrupados = {}

    for venta in todas_las_deudas:
        # Si ya pagó todo este ticket, lo ignoramos (opcional, si queres ver historial sacá esto)
        if venta.saldo_pendiente <= 0:
            continue

        # Normalizamos el nombre (para que "abril" y "Abril" sean la misma persona)
        nombre_cliente = venta.cliente.strip().title() if venta.cliente else "Desconocido"

        # Si el cliente no existe en nuestra lista, lo creamos
        if nombre_cliente not in clientes_agrupados:
            clientes_agrupados[nombre_cliente] = {
                'nombre': nombre_cliente,
                'total_deuda': 0,
                'tickets': []
            }
        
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

    context = {
        'clientes': clientes_agrupados.values() 
    }
    return render(request, 'gestion/deudores.html', context)