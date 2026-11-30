"""Pruebas de los cálculos del negocio contra las respuestas esperadas de mensajes_dev.jsonl."""

from datetime import datetime

import pytest

from app import reglas
from app.modelos import Interpretacion, ItemInterpretado


def _pedidos(casos_dev):
    return [c for c in casos_dev.values() if c["esperado"]["estado"] != "fuera_de_alcance"]


def _item(texto, skus, cantidad, unidad="unidad_venta", accion="agregar"):
    return ItemInterpretado(texto=texto, skus=skus, cantidad=cantidad, unidad=unidad, accion=accion)


def _comparar(pedido, esperado):
    obtenido = pedido.model_dump(exclude={"cliente_id", "mensaje_cliente"})
    assert obtenido == esperado


# --- Cálculos individuales -------------------------------------------------------------

def test_fecha_entrega_casos_dev(datos, casos_dev):
    for caso in _pedidos(casos_dev):
        entrada = caso["entrada"]
        cliente = datos.clientes[entrada["cliente_id"]]
        fecha = reglas.fecha_entrega(datetime.fromisoformat(entrada["fecha_hora"]), cliente.dias_visita)
        assert fecha.isoformat() == caso["esperado"]["fecha_entrega"], caso["id"]


def test_hora_de_corte(datos):
    dias = ("lunes", "jueves")
    # Domingo 22 de noviembre: antes y después de las 14:00 se entrega el lunes 23 o el jueves 26.
    assert reglas.fecha_entrega(datetime(2026, 11, 22, 13, 59), dias).isoformat() == "2026-11-23"
    assert reglas.fecha_entrega(datetime(2026, 11, 22, 14, 0), dias).isoformat() == "2026-11-26"


def test_precios_descuentos_y_subtotales_casos_dev(datos, casos_dev):
    for caso in _pedidos(casos_dev):
        for linea in caso["esperado"]["lineas"]:
            producto = datos.productos[linea["sku"]]
            assert producto.precio == linea["precio_unitario"], caso["id"]
            desc = reglas.descuento_pct(datos.escala, producto.categoria, linea["cantidad"])
            assert desc == linea["descuento_pct"], caso["id"]
            assert reglas.subtotal(linea["cantidad"], producto.precio, desc) == linea["subtotal"], caso["id"]


def test_total_casos_dev(casos_dev):
    for caso in _pedidos(casos_dev):
        esperado = caso["esperado"]
        assert reglas.total([l["subtotal"] for l in esperado["lineas"]]) == esperado["total"], caso["id"]


def test_credito_casos_dev(datos, casos_dev):
    for caso in _pedidos(casos_dev):
        esperado = caso["esperado"]
        cliente = datos.clientes[caso["entrada"]["cliente_id"]]
        excedido = reglas.credito_excedido(cliente, esperado["total"])
        assert excedido == ("credito_excedido" in esperado["motivos_revision"]), caso["id"]


def test_redondeo_mitad_hacia_arriba():
    # 1 × 0.125 = 0.125 → 0.13
    assert reglas.subtotal(1, 0.125, 0) == 0.13


@pytest.mark.parametrize(
    "cantidad, unidad, por_empaque, esperado",
    [
        (3, "unidad_venta", 24, 3),
        (48, "unidad_suelta", 24, 2),
        (36, "unidad_suelta", 24, None),
        (1, "docena", 12, 1),
        (1, "docena", 24, None),
        (0, "unidad_venta", 24, None),
    ],
)
def test_convertir_cantidad(cantidad, unidad, por_empaque, esperado):
    assert reglas.convertir_cantidad(cantidad, unidad, por_empaque) == esperado


def test_ultimo_pedido_entregado_ignora_cancelados(datos):
    # El último pedido de C009 (PED-00052) está cancelado; cuenta el anterior entregado.
    assert datos.ultimo_pedido_entregado("C009") == [("A07", 1), ("A16", 2), ("B04", 1)]


# --- Armado completo del pedido a partir de una interpretación -------------------------

CASOS_ARMADO = {
    "D001": Interpretacion(es_pedido=True, lo_de_siempre=False, items=[
        _item("72 botellas de agua pura cristal 600 ml", ["B07"], 72, "unidad_suelta"),
        _item("3 de jugo huerto naranja", ["B09"], 3),
        _item("5 shampoo birsa sobre 10 ml", ["P02"], 5),
    ]),
    "D002": Interpretacion(es_pedido=False, lo_de_siempre=False, items=[]),
    "D003": Interpretacion(es_pedido=True, lo_de_siempre=False, items=[
        _item("3 fardos de arroz ceiba de libra", ["A01"], 3),
        _item("naranjitas", ["B04", "B05"], 3),
    ]),
    "D017": Interpretacion(es_pedido=True, lo_de_siempre=True, items=[]),
    "D020": Interpretacion(es_pedido=True, lo_de_siempre=False, items=[
        _item("4 de frijol rojo", ["A04"], 4),
        _item("azúcar dulzura 5 lb: 2", ["A05"], 2),
        _item("que sean 5 de azúúcar dulzura 5 lb", ["A05"], 5, accion="corregir"),
    ]),
    "D027": Interpretacion(es_pedido=True, lo_de_siempre=False, items=[
        _item("dos de aceite girasol dordo 750 ml", ["A06"], 2),
        _item("24 displays de dulcitas chocolate", ["S02"], 24),
    ]),
    "D036": Interpretacion(es_pedido=True, lo_de_siempre=False, items=[
        _item("cerveza", [], 5),
        _item("1 mani la finca", ["S06"], 1),
        _item("1 nutrimezcla", ["A14"], 1),
    ]),
    "D047": Interpretacion(es_pedido=True, lo_de_siempre=True, items=[
        _item("1 de harina mazorca", ["A08"], 1),
        _item("dos lavaplatos brillo 450 g", ["L06"], 2),
    ]),
    "D084": Interpretacion(es_pedido=True, lo_de_siempre=False, items=[
        _item("una docena de cloro blancura", ["L03"], 1, "docena"),
        _item("2 fardos de coditos bella", ["A09"], 2),
    ]),
}


@pytest.mark.parametrize("caso_id", list(CASOS_ARMADO))
def test_armar_pedido_casos_dev(datos, casos_dev, caso_id):
    caso = casos_dev[caso_id]
    entrada = caso["entrada"]
    pedido = reglas.armar_pedido(
        datos, entrada["cliente_id"], datetime.fromisoformat(entrada["fecha_hora"]), CASOS_ARMADO[caso_id]
    )
    _comparar(pedido, caso["esperado"])


def test_cantidad_no_convertible(datos):
    interp = Interpretacion(es_pedido=True, lo_de_siempre=False, items=[
        _item("36 botellas de kola 600", ["B01"], 36, "unidad_suelta"),
    ])
    pedido = reglas.armar_pedido(datos, "C001", datetime(2026, 11, 23, 9, 0), interp)
    assert pedido.estado == "requiere_revision"
    assert pedido.lineas == []
    assert pedido.motivos_revision == ["cantidad_no_convertible"]


def test_quitar_producto_de_lo_de_siempre(datos):
    interp = Interpretacion(es_pedido=True, lo_de_siempre=True, items=[
        _item("sin la leche", ["A16"], None, accion="quitar"),
    ])
    pedido = reglas.armar_pedido(datos, "C009", datetime(2026, 12, 1, 7, 51), interp)
    assert [l.sku for l in pedido.lineas] == ["A06", "B04"]


def test_sku_inventado_por_el_modelo_no_entra_al_pedido(datos):
    interp = Interpretacion(es_pedido=True, lo_de_siempre=False, items=[
        _item("2 cajas de cerveza", ["X99"], 2),
    ])
    pedido = reglas.armar_pedido(datos, "C001", datetime(2026, 11, 23, 9, 0), interp)
    assert pedido.lineas == []
    assert pedido.motivos_revision == ["producto_no_existe"]
