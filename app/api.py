"""Servicio FastAPI según el contrato del Anexo."""

import logging
from contextlib import asynccontextmanager
from datetime import datetime
from functools import lru_cache

import httpx
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field, field_validator

from app import config
from app.asistente import Asistente
from app.datos import Datos, obtener_datos
from app.modelos import Pedido
from app.observabilidad import asegurar_experimento, configurar_trazas

logger = logging.getLogger(__name__)



@asynccontextmanager
async def lifespan(_: FastAPI):
    configurar_trazas()
    yield


app = FastAPI(title="NovaDistribuidora · Toma de pedidos", lifespan=lifespan)


class SolicitudPedido(BaseModel):
    cliente_id: str = Field(min_length=1)
    fecha_hora: str = Field(description="Recepción del último mensaje, AAAA-MM-DDTHH:MM (hora de Guatemala).")
    mensajes: list[str] = Field(min_length=1)

    @field_validator("fecha_hora")
    @classmethod
    def validar_fecha_hora(cls, valor: str) -> str:
        try:
            datetime.strptime(valor, "%Y-%m-%dT%H:%M")
        except ValueError:
            raise ValueError("fecha_hora debe tener el formato AAAA-MM-DDTHH:MM") from None
        return valor

    @field_validator("mensajes")
    @classmethod
    def validar_mensajes(cls, valor: list[str]) -> list[str]:
        if any(not m.strip() for m in valor):
            raise ValueError("mensajes no puede contener mensajes vacíos")
        return valor


@lru_cache
def obtener_asistente() -> Asistente:
    return Asistente(obtener_datos())


def mlflow_disponible() -> bool:
    try:
        return httpx.get(f"{config.MLFLOW_TRACKING_URI}/health", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


@app.post("/v1/pedidos/interpretar", response_model=Pedido)
def interpretar(
    solicitud: SolicitudPedido,
    datos: Datos = Depends(obtener_datos),
    asistente: Asistente = Depends(obtener_asistente),
) -> Pedido:
    if solicitud.cliente_id not in datos.clientes:
        raise HTTPException(status_code=404, detail=f"El cliente {solicitud.cliente_id} no existe")
    fecha_hora = datetime.strptime(solicitud.fecha_hora, "%Y-%m-%dT%H:%M")
    asegurar_experimento()
    try:
        return asistente.procesar(solicitud.cliente_id, fecha_hora, solicitud.mensajes)
    except Exception:
        logger.exception("Error al interpretar el pedido")
        raise HTTPException(status_code=503, detail="No se pudo interpretar el pedido; intente de nuevo")


@app.get("/health")
def health() -> dict:
    if mlflow_disponible():
        return {"estado": "ok"}
    return {"estado": "degradado", "motivo": "MLflow no está disponible"}
