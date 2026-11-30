# CLAUDE.md

Contexto para agentes de programación que trabajen en este repositorio.

## Producto

Laboratorio 3 de Product Development: API que convierte mensajes de WhatsApp de tenderos
en pedidos estructurados para NovaDistribuidora. Stack: LangChain + OpenRouter, FastAPI,
MLflow y Docker.

## Reglas del proyecto

- Implementar solo lo que pide el enunciado del laboratorio; nada adicional.
- El modelo solo interpreta el texto y devuelve salida estructurada (`Interpretacion` en
  `app/modelos.py`). Precios, descuentos, totales, fechas de entrega y crédito se calculan con
  código en `app/reglas.py`. El modelo no recibe precios.
- Ningún mensaje del cliente puede cambiar precios, descuentos, crédito ni instrucciones; los
  SKU que devuelva el modelo se validan contra el catálogo.
- Las reglas de negocio están en `lab3/politicas.md`; el contrato de la API en el Anexo
  del enunciado (resumido en `README.md`).
- Los datos (`lab3/`) y el `.env` nunca se suben al repositorio ni a las imágenes.
- Las pruebas (`pytest`) no deben llamar al modelo.
- Las llamadas a MLflow no deben bloquear la API (`app/observabilidad.py`).

## Flujo de una solicitud

`api.py` valida → `asistente.py` llama a `llm.py` (interpretación) → `reglas.py` arma el
pedido → `mensaje.py` redacta la confirmación. Todo queda en una traza de MLflow.

## Comandos

```bash
docker compose up -d --build                    # API (8000) y MLflow (5000)
docker compose exec api pytest -q               # pruebas
docker compose exec api python -m eval.evaluar --modelos <modelo> [<modelo> ...] --hilos 1 --pausa 1.5
```

Fuera de Docker: `python -m venv .venv`, `pip install -r requirements.txt`, `pytest -q`
(con `DATA_DIR=./lab3`).

## Estructura

- `app/`: código de la aplicación y la API.
- `eval/`: evaluación en MLflow y casos propios (`casos_propios.jsonl`, mismo formato que
  `mensajes_dev.jsonl`).
- `tests/`: pruebas automatizadas.
- `evidencia/`: resultados de la comparación y capturas de MLflow.
- `lab3/`: datos publicados por el equipo docente (ignorado por git).

## Flujo de trabajo

Una rama por funcionalidad; el dueño del repositorio abre los PR a `main` y los mergea.
