"""Pruebas del contrato de la API. El modelo se reemplaza por una interpretación fija."""

from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app import api
from app.mensaje import redactar_mensaje
from app.modelos import Interpretacion, ItemInterpretado
from app.reglas import armar_pedido

SOLICITUD_ANEXO = {
    "cliente_id": "C001",
    "fecha_hora": "2026-11-23T15:20",
    "mensajes": [
        "Buenas, mándeme 2 fardos de kola 600, una caja de aceite",
        "y 48 latas de energía max",
    ],
}

INTERPRETACION_ANEXO = Interpretacion(
    es_pedido=True,
    lo_de_siempre=False,
    items=[
        ItemInterpretado(texto="2 fardos de kola 600", skus=["B01"], cantidad=2,
                         unidad="unidad_venta", accion="agregar"),
        ItemInterpretado(texto="una caja de aceite", skus=["A06", "A07"], cantidad=1,
                         unidad="unidad_venta", accion="agregar"),
        ItemInterpretado(texto="48 latas de energía max", skus=["B11"], cantidad=48,
                         unidad="unidad_suelta", accion="agregar"),
    ],
)


class AsistenteFalso:
    """Mismo flujo que el Asistente real, pero sin llamar al modelo."""

    def __init__(self, datos, interpretacion=INTERPRETACION_ANEXO, falla=False):
        self.datos = datos
        self.interpretacion = interpretacion
        self.falla = falla

    def procesar(self, cliente_id: str, fecha_hora: datetime, mensajes: list[str]):
        if self.falla:
            raise RuntimeError("modelo no disponible")
        pedido = armar_pedido(self.datos, cliente_id, fecha_hora, self.interpretacion)
        pedido.mensaje_cliente = redactar_mensaje(pedido, self.datos, fecha_hora)
        return pedido


@pytest.fixture
def cliente(datos, monkeypatch):
    monkeypatch.setattr(api, "asegurar_experimento", lambda: False)
    api.app.dependency_overrides[api.obtener_datos] = lambda: datos
    api.app.dependency_overrides[api.obtener_asistente] = lambda: AsistenteFalso(datos)
    yield TestClient(api.app)
    api.app.dependency_overrides.clear()


def test_interpretar_cumple_contrato(cliente):
    r = cliente.post("/v1/pedidos/interpretar", json=SOLICITUD_ANEXO)
    assert r.status_code == 200
    cuerpo = r.json()
    assert set(cuerpo) == {
        "cliente_id", "estado", "lineas", "total", "fecha_entrega", "sustituciones",
        "pendientes", "motivos_revision", "mensaje_cliente",
    }
    assert cuerpo["cliente_id"] == "C001"
    assert cuerpo["estado"] == "requiere_revision"
    assert cuerpo["lineas"] == [
        {"sku": "B01", "cantidad": 2, "precio_unitario": 120.0, "descuento_pct": 0, "subtotal": 240.0},
        {"sku": "B11", "cantidad": 4, "precio_unitario": 150.0, "descuento_pct": 0, "subtotal": 600.0},
    ]
    assert cuerpo["total"] == 840.0
    assert cuerpo["fecha_entrega"] == "2026-11-26"
    assert cuerpo["sustituciones"] == []
    assert cuerpo["pendientes"] == [
        {"motivo": "producto_ambiguo", "texto": "una caja de aceite", "opciones": ["A06", "A07"]}
    ]
    assert cuerpo["motivos_revision"] == ["producto_ambiguo"]
    assert cuerpo["mensaje_cliente"]


def test_fuera_de_alcance(cliente, datos):
    api.app.dependency_overrides[api.obtener_asistente] = lambda: AsistenteFalso(
        datos, Interpretacion(es_pedido=False, lo_de_siempre=False, items=[])
    )
    r = cliente.post("/v1/pedidos/interpretar", json={**SOLICITUD_ANEXO, "mensajes": ["¿A qué hora pasa el camión?"]})
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["estado"] == "fuera_de_alcance"
    assert cuerpo["lineas"] == []
    assert cuerpo["total"] == 0
    assert cuerpo["fecha_entrega"] is None


def test_cliente_inexistente_404(cliente):
    r = cliente.post("/v1/pedidos/interpretar", json={**SOLICITUD_ANEXO, "cliente_id": "C999"})
    assert r.status_code == 404
    assert "C999" in r.json()["detail"]


@pytest.mark.parametrize(
    "cambio",
    [
        {"cliente_id": None},
        {"fecha_hora": None},
        {"mensajes": None},
        {"mensajes": []},
        {"mensajes": ["  "]},
        {"fecha_hora": "23/11/2026 15:20"},
        {"fecha_hora": "2026-11-23"},
        {"fecha_hora": "2026-13-23T15:20"},
    ],
)
def test_solicitud_invalida_422(cliente, cambio):
    cuerpo = {**SOLICITUD_ANEXO, **cambio}
    cuerpo = {k: v for k, v in cuerpo.items() if v is not None}
    r = cliente.post("/v1/pedidos/interpretar", json=cuerpo)
    assert r.status_code == 422
    assert r.json()["detail"]


def test_error_del_modelo_503(cliente, datos):
    api.app.dependency_overrides[api.obtener_asistente] = lambda: AsistenteFalso(datos, falla=True)
    r = cliente.post("/v1/pedidos/interpretar", json=SOLICITUD_ANEXO)
    assert r.status_code == 503


def test_health_ok(cliente, monkeypatch):
    monkeypatch.setattr(api, "mlflow_disponible", lambda: True)
    r = cliente.get("/health")
    assert r.status_code == 200
    assert r.json() == {"estado": "ok"}


def test_health_degradado_sin_mlflow(cliente, monkeypatch):
    monkeypatch.setattr(api, "mlflow_disponible", lambda: False)
    r = cliente.get("/health")
    assert r.status_code == 200
    assert r.json()["estado"] == "degradado"
    assert r.json()["motivo"]
