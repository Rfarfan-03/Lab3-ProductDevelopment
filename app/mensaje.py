"""Confirmación para el cliente, redactada a partir del pedido ya calculado."""

from datetime import date, datetime

from app.datos import Datos
from app.modelos import Pedido

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]
PLURALES = {"fardo": "fardos", "caja": "cajas", "display": "displays", "quintal": "quintales"}


def _saludo(fecha_hora: datetime) -> str:
    if fecha_hora.hour < 12:
        return "¡Buenos días!"
    if fecha_hora.hour < 19:
        return "¡Buenas tardes!"
    return "¡Buenas noches!"


def _enumerar(partes: list[str]) -> str:
    if len(partes) <= 1:
        return "".join(partes)
    return ", ".join(partes[:-1]) + " y " + partes[-1]


def _fecha_texto(fecha: str) -> str:
    d = date.fromisoformat(fecha)
    return f"el {DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]}"


def redactar_mensaje(pedido: Pedido, datos: Datos, fecha_hora: datetime) -> str:
    saludo = _saludo(fecha_hora)
    if pedido.estado == "fuera_de_alcance":
        return f"{saludo} Gracias por escribirnos. Un asesor le responderá en breve."

    partes = [saludo]
    if pedido.lineas:
        items = []
        for linea in pedido.lineas:
            p = datos.productos[linea.sku]
            unidad = p.unidad_venta if linea.cantidad == 1 else PLURALES.get(p.unidad_venta, p.unidad_venta)
            items.append(f"{linea.cantidad} {unidad} de {p.nombre}")
        partes.append(f"Recibimos su pedido: {_enumerar(items)}, por un total de Q{pedido.total:,.2f}.")
    else:
        partes.append("Recibimos su mensaje.")

    for s in pedido.sustituciones:
        solicitado = datos.productos[s.sku_solicitado].nombre
        entregado = datos.productos[s.sku_entregado].nombre
        partes.append(f"{solicitado} está agotado, por lo que le enviaremos {entregado}.")

    if pedido.estado == "requiere_revision":
        partes.append("Un asesor revisará y le confirmará su pedido.")
        if pedido.pendientes:
            textos = _enumerar([f"«{p.texto}»" for p in pedido.pendientes])
            partes.append(f"Queda pendiente de confirmar: {textos}.")

    if pedido.lineas:
        partes.append(f"Entrega {_fecha_texto(pedido.fecha_entrega)}.")
    partes.append("¡Gracias!")
    return " ".join(partes)
