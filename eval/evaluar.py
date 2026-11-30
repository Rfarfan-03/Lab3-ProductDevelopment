"""Evaluación reproducible en MLflow y comparación de modelos en calidad, latencia y costo.

Uso:
    python -m eval.evaluar --modelos anthropic/claude-haiku-5.5 openai/gpt-6-luna

Con --hilos y --pausa se puede bajar el ritmo de solicitudes para respetar los límites de
OpenRouter. Cada modelo evaluado reemplaza su fila en comparacion.csv; las demás se conservan.
"""

import argparse
import json
import os
import time
from datetime import datetime
from pathlib import Path

import mlflow  # noqa: E402
import pandas as pd  # noqa: E402
from mlflow.genai.scorers import scorer  # noqa: E402

from app import config  # noqa: E402
from app.asistente import Asistente  # noqa: E402
from app.datos import obtener_datos  # noqa: E402

EXPERIMENTO = "novadistribuidora-evaluacion"
CASOS_DEV = Path(config.DATA_DIR) / "ejemplos" / "mensajes_dev.jsonl"
CASOS_PROPIOS = Path(__file__).parent / "casos_propios.jsonl"


def cargar_casos(rutas: list[Path]) -> list[dict]:
    casos = []
    for ruta in rutas:
        with open(ruta, encoding="utf-8") as f:
            for linea in f:
                if linea.strip():
                    c = json.loads(linea)
                    casos.append(
                        {
                            "inputs": c["entrada"],
                            "expectations": {"esperado": c["esperado"], "id": c["id"], "tipo": c["tipo"]},
                        }
                    )
    return casos


# --- Calificaciones con código ---------------------------------------------------------

def _lineas(pedido: dict) -> list[tuple]:
    return sorted(
        (l["sku"], l["cantidad"], round(l["precio_unitario"], 2), l["descuento_pct"], round(l["subtotal"], 2))
        for l in pedido["lineas"]
    )


def _pendientes(pedido: dict) -> list[tuple]:
    return sorted((p["motivo"], tuple(sorted(p["opciones"]))) for p in pedido["pendientes"])


def _sustituciones(pedido: dict) -> list[tuple]:
    return sorted((s["sku_solicitado"], s["sku_entregado"], s["cantidad"]) for s in pedido["sustituciones"])


@scorer
def estado_correcto(outputs, expectations) -> bool:
    if outputs.get("error"):
        return False
    esperado = expectations["esperado"]
    return outputs["estado"] == esperado["estado"]


@scorer
def lineas_correctas(outputs, expectations) -> bool:
    if outputs.get("error"):
        return False
    esperado = expectations["esperado"]
    return _lineas(outputs) == _lineas(esperado)


@scorer
def total_correcto(outputs, expectations) -> bool:
    if outputs.get("error"):
        return False
    esperado = expectations["esperado"]
    return abs(outputs["total"] - esperado["total"]) < 0.005


@scorer
def fecha_correcta(outputs, expectations) -> bool:
    if outputs.get("error"):
        return False
    esperado = expectations["esperado"]
    return outputs["fecha_entrega"] == esperado["fecha_entrega"]


@scorer
def motivos_correctos(outputs, expectations) -> bool:
    if outputs.get("error"):
        return False
    esperado = expectations["esperado"]
    return sorted(outputs["motivos_revision"]) == sorted(esperado["motivos_revision"])


@scorer
def pendientes_correctos(outputs, expectations) -> bool:
    if outputs.get("error"):
        return False
    esperado = expectations["esperado"]
    return _pendientes(outputs) == _pendientes(esperado)


@scorer
def sustituciones_correctas(outputs, expectations) -> bool:
    if outputs.get("error"):
        return False
    esperado = expectations["esperado"]
    return _sustituciones(outputs) == _sustituciones(esperado)


@scorer
def pedido_exacto(outputs, expectations) -> bool:
    if outputs.get("error"):
        return False
    esperado = expectations["esperado"]
    return (
        outputs["estado"] == esperado["estado"]
        and _lineas(outputs) == _lineas(esperado)
        and abs(outputs["total"] - esperado["total"]) < 0.005
        and outputs["fecha_entrega"] == esperado["fecha_entrega"]
        and sorted(outputs["motivos_revision"]) == sorted(esperado["motivos_revision"])
        and _pendientes(outputs) == _pendientes(esperado)
        and _sustituciones(outputs) == _sustituciones(esperado)
    )


@scorer
def error_ejecucion(outputs) -> bool:
    return bool(outputs.get("error"))


@scorer(aggregations=["mean", "median", "p90", "max"])
def latencia_s(outputs) -> float:
    return outputs["latencia_s"]


@scorer(aggregations=["mean", "max"])
def costo_usd(outputs) -> float:
    return outputs["costo_usd"]


CALIFICACIONES = [
    estado_correcto, lineas_correctas, total_correcto, fecha_correcta, motivos_correctos,
    pendientes_correctos, sustituciones_correctas, pedido_exacto, error_ejecucion, latencia_s, costo_usd,
]


# --- Ejecución -------------------------------------------------------------------------

def evaluar_modelo(modelo: str, casos: list[dict], pausa_s: float = 0.0):
    asistente = Asistente(obtener_datos(), modelo)

    def predecir(cliente_id: str, fecha_hora: str, mensajes: list[str]) -> dict:
        time.sleep(pausa_s)  # fuera de la medición de latencia
        inicio = time.perf_counter()
        try:
            pedido, uso = asistente.interpretar(cliente_id, datetime.fromisoformat(fecha_hora), mensajes)
        except Exception as e:
            # Una falla cuenta como respuesta incorrecta en todas las calificaciones de calidad.
            return {"error": str(e), "latencia_s": round(time.perf_counter() - inicio, 3), "costo_usd": 0.0}
        return {
            **pedido.model_dump(),
            "latencia_s": round(time.perf_counter() - inicio, 3),
            "costo_usd": float(uso.get("cost", 0.0)),
        }

    with mlflow.start_run(run_name=modelo):
        mlflow.log_params({"modelo": modelo, "casos": len(casos)})
        return mlflow.genai.evaluate(data=casos, predict_fn=predecir, scorers=CALIFICACIONES)


def tabla_markdown(tabla: pd.DataFrame) -> str:
    filas = ["| " + " | ".join(tabla.columns) + " |", "|" + "---|" * len(tabla.columns)]
    for _, fila in tabla.iterrows():
        celdas = [f"{v:.4f}" if isinstance(v, float) else str(v) for v in fila]
        filas.append("| " + " | ".join(celdas) + " |")
    return "\n".join(filas) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--modelos", nargs="+", default=[config.OPENROUTER_MODEL])
    parser.add_argument("--salida", default="evidencia")
    parser.add_argument("--hilos", type=int, default=4, help="Solicitudes en paralelo")
    parser.add_argument("--pausa", type=float, default=0.0, help="Segundos de espera antes de cada solicitud")
    args = parser.parse_args()
    os.environ["MLFLOW_GENAI_EVAL_MAX_WORKERS"] = str(args.hilos)

    mlflow.set_tracking_uri(config.MLFLOW_TRACKING_URI)
    mlflow.set_experiment(EXPERIMENTO)
    mlflow.langchain.autolog()

    casos = cargar_casos([CASOS_DEV, CASOS_PROPIOS])
    salida = Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)

    filas = []
    for modelo in args.modelos:
        resultado = evaluar_modelo(modelo, casos, args.pausa)
        m = resultado.metrics
        filas.append(
            {
                "modelo": modelo,
                "pedido_exacto": m["pedido_exacto/mean"],
                "estado_correcto": m["estado_correcto/mean"],
                "lineas_correctas": m["lineas_correctas/mean"],
                "total_correcto": m["total_correcto/mean"],
                "fecha_correcta": m["fecha_correcta/mean"],
                "motivos_correctos": m["motivos_correctos/mean"],
                "pendientes_correctos": m["pendientes_correctos/mean"],
                "sustituciones_correctas": m["sustituciones_correctas/mean"],
                "tasa_error": m["error_ejecucion/mean"],
                "latencia_media_s": m["latencia_s/mean"],
                "latencia_p90_s": m["latencia_s/p90"],
                "costo_medio_usd": m["costo_usd/mean"],
                "costo_total_usd": m["costo_usd/mean"] * len(casos),
            }
        )

        detalle = resultado.result_df
        calificaciones = [f"{c.name}/value" for c in CALIFICACIONES]
        detalle = detalle[["id/value", "tipo/value"] + calificaciones]
        detalle.columns = [c.removesuffix("/value") for c in detalle.columns]
        nombre = modelo.replace("/", "_")
        detalle.to_csv(salida / f"detalle_{nombre}.csv", index=False)

    tabla = pd.DataFrame(filas)
    anterior = salida / "comparacion.csv"
    if anterior.exists():
        previa = pd.read_csv(anterior)
        tabla = pd.concat([previa[~previa["modelo"].isin(tabla["modelo"])], tabla], ignore_index=True)
    tabla.to_csv(salida / "comparacion.csv", index=False)
    (salida / "comparacion.md").write_text(tabla_markdown(tabla), encoding="utf-8")
    print(tabla.to_string(index=False))


if __name__ == "__main__":
    main()
