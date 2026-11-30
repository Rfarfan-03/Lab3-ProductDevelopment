"""Flujo completo: modelo (interpretación) → reglas de negocio (código) → confirmación."""

from datetime import datetime

from app.datos import Datos
from app.llm import crear_cadena, interpretar_mensajes
from app.mensaje import redactar_mensaje
from app.modelos import Pedido
from app.reglas import armar_pedido


class Asistente:
    def __init__(self, datos: Datos, modelo: str | None = None):
        self.datos = datos
        self.cadena = crear_cadena(datos, modelo)

    def procesar(self, cliente_id: str, fecha_hora: datetime, mensajes: list[str]) -> Pedido:
        interpretacion = interpretar_mensajes(self.cadena, mensajes)
        pedido = armar_pedido(self.datos, cliente_id, fecha_hora, interpretacion)
        pedido.mensaje_cliente = redactar_mensaje(pedido, self.datos, fecha_hora)
        return pedido
