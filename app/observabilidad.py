"""Trazas en MLflow. Si MLflow no está disponible, la aplicación sigue funcionando."""

import logging
import os
from concurrent.futures import ThreadPoolExecutor

# Fallar rápido si el servidor de MLflow no responde, en lugar de reintentar durante minutos.
os.environ.setdefault("MLFLOW_HTTP_REQUEST_MAX_RETRIES", "0")
os.environ.setdefault("MLFLOW_HTTP_REQUEST_TIMEOUT", "3")

import httpx  # noqa: E402
import mlflow  # noqa: E402

from app import config  # noqa: E402

logger = logging.getLogger(__name__)
_experimento_listo = False
# Las llamadas a MLflow corren en hilos aparte: si el servidor está caído, la resolución DNS
# puede tardar varios segundos y no debe bloquear las respuestas de la API.
_ejecutor = ThreadPoolExecutor(max_workers=4)


def configurar_trazas() -> None:
    mlflow.set_tracking_uri(config.MLFLOW_TRACKING_URI)
    mlflow.langchain.autolog()
    preparar_experimento()


def _asegurar_experimento() -> None:
    global _experimento_listo
    try:
        mlflow.set_experiment(config.MLFLOW_EXPERIMENT)
        _experimento_listo = True
    except Exception:
        logger.warning("MLflow no está disponible; las trazas se registrarán cuando vuelva")


def preparar_experimento() -> None:
    """Crea o selecciona el experimento en segundo plano mientras MLflow no haya respondido."""
    if not _experimento_listo:
        _ejecutor.submit(_asegurar_experimento)


def _ping_mlflow() -> bool:
    return httpx.get(f"{config.MLFLOW_TRACKING_URI}/health", timeout=2).status_code == 200


def mlflow_disponible(limite_s: float = 1.0) -> bool:
    try:
        return _ejecutor.submit(_ping_mlflow).result(timeout=limite_s)
    except Exception:
        return False
