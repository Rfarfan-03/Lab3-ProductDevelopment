import json
from pathlib import Path

import pytest

from app import config
from app.datos import Datos


@pytest.fixture(scope="session")
def datos() -> Datos:
    return Datos(config.DATA_DIR)


@pytest.fixture(scope="session")
def casos_dev() -> dict[str, dict]:
    ruta = Path(config.DATA_DIR) / "ejemplos" / "mensajes_dev.jsonl"
    with open(ruta, encoding="utf-8") as f:
        casos = [json.loads(linea) for linea in f if linea.strip()]
    return {c["id"]: c for c in casos}
