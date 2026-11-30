"""Trazas en MLflow. Si MLflow no está disponible, la aplicación sigue funcionando."""

import logging
import os

# Fallar rápido si el servidor de MLflow no responde, en lugar de reintentar durante minutos.
os.environ.setdefault("MLFLOW_HTTP_REQUEST_MAX_RETRIES", "0")
os.environ.setdefault("MLFLOW_HTTP_REQUEST_TIMEOUT", "3")

import mlflow  # noqa: E402

from app import config  # noqa: E402

logger = logging.getLogger(__name__)
_experimento_listo = False


def configurar_trazas() -> None:
    mlflow.set_tracking_uri(config.MLFLOW_TRACKING_URI)
    mlflow.langchain.autolog()
    asegurar_experimento()


def asegurar_experimento() -> bool:
    """Crea o selecciona el experimento; se reintenta mientras MLflow no haya respondido."""
    global _experimento_listo
    if not _experimento_listo:
        try:
            mlflow.set_experiment(config.MLFLOW_EXPERIMENT)
            _experimento_listo = True
        except Exception:
            logger.warning("MLflow no está disponible; las trazas se registrarán cuando vuelva")
    return _experimento_listo
