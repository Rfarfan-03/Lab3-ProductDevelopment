"""Flujo completo: modelo (interpretación) → reglas de negocio (código) → confirmación."""

from datetime import datetime

import mlflow

from app.datos import Datos
from app.llm import crear_cadena, interpretar_mensajes
from app.mensaje import redactar_mensaje
from app.modelos import Pedido
from app.reglas import armar_pedido


class Asistente:
    def __init__(self, datos: Datos, modelo: str | None = None):
        self.datos = datos
        self.cadena = crear_cadena(datos, modelo)

    @mlflow.trace(name="interpretar_pedido")
    def interpretar(
        self, cliente_id: str, fecha_hora: datetime, mensajes: list[str]
    ) -> tuple[Pedido, dict]:
        """Devuelve el pedido y el uso del modelo (tokens y costo reportados por OpenRouter)."""
        interpretacion, uso = interpretar_mensajes(self.cadena, mensajes)
        pedido = armar_pedido(self.datos, cliente_id, fecha_hora, interpretacion)
        pedido.mensaje_cliente = redactar_mensaje(pedido, self.datos, fecha_hora)

        span = mlflow.get_current_active_span()
        if span is not None:
            span.set_attributes(
                {
                    "cliente_id": cliente_id,
                    "estado": pedido.estado,
                    "costo_usd": uso.get("cost", 0.0),
                    "tokens_entrada": uso.get("prompt_tokens", 0),
                    "tokens_salida": uso.get("completion_tokens", 0),
                }
            )
        return pedido, uso

    def procesar(self, cliente_id: str, fecha_hora: datetime, mensajes: list[str]) -> Pedido:
        return self.interpretar(cliente_id, fecha_hora, mensajes)[0]
