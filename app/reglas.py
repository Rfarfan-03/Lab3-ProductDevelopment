"""Reglas del negocio (politicas.md) aplicadas con código, sin intervención del modelo."""

import unicodedata
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from app.datos import Cliente, Datos, EscalaDescuento
from app.modelos import Interpretacion, ItemInterpretado, Linea, Pedido, Pendiente, Sustitucion

HORA_CORTE = 14
DIAS_SEMANA = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
DOS_DECIMALES = Decimal("0.01")


def _sin_tildes(texto: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn"
    )


# --- Cálculos --------------------------------------------------------------------------

def descuento_pct(escala: list[EscalaDescuento], categoria: str, cantidad: int) -> float:
    """Mayor porcentaje de la categoría cuyo mínimo alcanza la cantidad de la línea."""
    aplicables = [
        e.descuento_pct
        for e in escala
        if e.categoria == categoria and cantidad >= e.cantidad_minima
    ]
    return max(aplicables, default=0)


def subtotal(cantidad: int, precio: float, descuento: float) -> float:
    """cantidad × precio × (1 − descuento/100), redondeado a 2 decimales (mitad hacia arriba)."""
    valor = Decimal(cantidad) * Decimal(str(precio)) * (1 - Decimal(str(descuento)) / 100)
    return float(valor.quantize(DOS_DECIMALES, rounding=ROUND_HALF_UP))


def total(subtotales: list[float]) -> float:
    suma = sum((Decimal(str(s)) for s in subtotales), Decimal("0"))
    return float(suma.quantize(DOS_DECIMALES, rounding=ROUND_HALF_UP))


def credito_excedido(cliente: Cliente, total_pedido: float) -> bool:
    return Decimal(str(cliente.saldo_pendiente)) + Decimal(str(total_pedido)) > Decimal(
        str(cliente.limite_credito)
    )


def fecha_entrega(fecha_hora: datetime, dias_visita: tuple[str, ...]) -> date:
    """Primera visita de la ruta posterior a la recepción; desde las 14:00 cuenta el día siguiente."""
    recepcion = fecha_hora.date()
    if fecha_hora.hour >= HORA_CORTE:
        recepcion += timedelta(days=1)
    visitas = {DIAS_SEMANA.index(_sin_tildes(d)) for d in dias_visita}
    dia = recepcion + timedelta(days=1)
    while dia.weekday() not in visitas:
        dia += timedelta(days=1)
    return dia


def convertir_cantidad(cantidad: int, unidad: str, unidades_por_empaque: int) -> int | None:
    """Cantidad en unidades de venta, o None si la conversión no es exacta."""
    if cantidad <= 0:
        return None
    if unidad == "unidad_venta":
        return cantidad
    unidades = cantidad * 12 if unidad == "docena" else cantidad
    if unidades % unidades_por_empaque != 0:
        return None
    return unidades // unidades_por_empaque


# --- Armado del pedido -----------------------------------------------------------------

def _aplicar_item(
    item: ItemInterpretado,
    datos: Datos,
    cantidades: dict[str, int],
    pendientes: list[Pendiente],
) -> None:
    skus = [s for s in item.skus if s in datos.productos]

    if item.accion == "quitar":
        for sku in skus:
            cantidades.pop(sku, None)
        return

    if not skus:
        pendientes.append(Pendiente(motivo="producto_no_existe", texto=item.texto, opciones=[]))
        return
    if len(skus) > 1:
        orden = list(datos.productos)
        opciones = sorted(set(skus), key=orden.index)
        pendientes.append(
            Pendiente(motivo="producto_ambiguo", texto=item.texto, opciones=opciones)
        )
        return

    sku = skus[0]
    producto = datos.productos[sku]
    cantidad = convertir_cantidad(
        item.cantidad if item.cantidad is not None else 1,
        item.unidad,
        producto.unidades_por_empaque,
    )
    if cantidad is None:
        pendientes.append(
            Pendiente(motivo="cantidad_no_convertible", texto=item.texto, opciones=[sku])
        )
        return

    if item.accion == "corregir":
        cantidades[sku] = cantidad
    else:
        cantidades[sku] = cantidades.get(sku, 0) + cantidad


def _aplicar_disponibilidad(
    datos: Datos,
    cantidades: dict[str, int],
    pendientes: list[Pendiente],
) -> tuple[dict[str, int], list[Sustitucion]]:
    """Reemplaza agotados por su sustituto disponible; sin sustituto, registra un pendiente."""
    entregar: dict[str, int] = {}
    sustituciones: list[Sustitucion] = []
    for sku, cantidad in cantidades.items():
        producto = datos.productos[sku]
        if producto.disponible:
            entregar[sku] = entregar.get(sku, 0) + cantidad
            continue
        sustituto = datos.productos.get(producto.sustituto_sku) if producto.sustituto_sku else None
        if sustituto is not None and sustituto.disponible:
            entregar[sustituto.sku] = entregar.get(sustituto.sku, 0) + cantidad
            sustituciones.append(
                Sustitucion(sku_solicitado=sku, sku_entregado=sustituto.sku, cantidad=cantidad)
            )
        else:
            pendientes.append(
                Pendiente(motivo="agotado_sin_sustituto", texto=producto.nombre, opciones=[sku])
            )
    return entregar, sustituciones


def fuera_de_alcance(cliente_id: str) -> Pedido:
    return Pedido(
        cliente_id=cliente_id,
        estado="fuera_de_alcance",
        lineas=[],
        total=0.0,
        fecha_entrega=None,
        sustituciones=[],
        pendientes=[],
        motivos_revision=[],
    )


def armar_pedido(
    datos: Datos,
    cliente_id: str,
    fecha_hora: datetime,
    interpretacion: Interpretacion,
) -> Pedido:
    """Convierte la interpretación del modelo en el pedido final aplicando politicas.md."""
    if not interpretacion.es_pedido:
        return fuera_de_alcance(cliente_id)

    cliente = datos.clientes[cliente_id]
    cantidades: dict[str, int] = {}
    pendientes: list[Pendiente] = []

    if interpretacion.lo_de_siempre:
        for sku, cantidad in datos.ultimo_pedido_entregado(cliente_id):
            cantidades[sku] = cantidades.get(sku, 0) + cantidad

    for item in interpretacion.items:
        _aplicar_item(item, datos, cantidades, pendientes)

    entregar, sustituciones = _aplicar_disponibilidad(datos, cantidades, pendientes)

    if not entregar and not pendientes:
        return fuera_de_alcance(cliente_id)

    lineas = []
    for sku, cantidad in entregar.items():
        producto = datos.productos[sku]
        desc = descuento_pct(datos.escala, producto.categoria, cantidad)
        lineas.append(
            Linea(
                sku=sku,
                cantidad=cantidad,
                precio_unitario=producto.precio,
                descuento_pct=desc,
                subtotal=subtotal(cantidad, producto.precio, desc),
            )
        )
    total_pedido = total([l.subtotal for l in lineas])

    motivos = list(dict.fromkeys(p.motivo for p in pendientes))
    if credito_excedido(cliente, total_pedido):
        motivos.append("credito_excedido")

    estado = "confirmado" if lineas and not motivos else "requiere_revision"

    return Pedido(
        cliente_id=cliente_id,
        estado=estado,
        lineas=lineas,
        total=total_pedido,
        fecha_entrega=fecha_entrega(fecha_hora, cliente.dias_visita).isoformat(),
        sustituciones=sustituciones,
        pendientes=pendientes,
        motivos_revision=motivos,
    )
