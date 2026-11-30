# NovaDistribuidora · Toma de pedidos por WhatsApp

API que convierte los mensajes informales que los tenderos envían por WhatsApp en pedidos
estructurados y verificables. Un modelo de lenguaje (LangChain + OpenRouter) interpreta los
mensajes con salida estructurada; las reglas del negocio (precios, descuentos, totales, fechas
y crédito) se aplican con código probado. Cada solicitud deja una traza en MLflow y la calidad
se mide con una evaluación reproducible.

## Requisitos

- Docker y Docker Compose.
- Una clave de [OpenRouter](https://openrouter.ai/keys).
- Los archivos publicados en el GES (`datos/`, `politicas.md`, `catalogo_problemas.md`, `ejemplos/`).

## Levantar el producto

1. Clonar el repositorio y colocar los archivos publicados en la carpeta **`lab3/`** en la raíz
   del repositorio, respetando su estructura:

   ```
   lab3/
   ├── datos/
   │   ├── productos.parquet
   │   ├── sinonimos.parquet
   │   ├── precios_escala.parquet
   │   ├── clientes.parquet
   │   └── historial_pedidos.parquet
   ├── ejemplos/mensajes_dev.jsonl
   ├── politicas.md
   └── catalogo_problemas.md
   ```

   La carpeta está en `.gitignore` y en `.dockerignore`: los datos no forman parte del
   repositorio ni de las imágenes; se montan en el contenedor al ejecutar.

2. Crear el `.env` a partir de la plantilla y colocar la clave de OpenRouter:

   ```bash
   cp .env.example .env
   # editar .env: OPENROUTER_API_KEY=sk-or-...
   ```

   El modelo entregado es el de `OPENROUTER_MODEL` en `.env.example` (`anthropic/claude-haiku-5.5`).

3. Levantar la API y MLflow:

   ```bash
   docker compose up -d --build
   ```

   | Servicio | URL |
   |---|---|
   | API | http://localhost:8000 (documentación en `/docs`) |
   | MLflow | http://localhost:5000 |

## Uso de la API

```bash
curl -X POST http://localhost:8000/v1/pedidos/interpretar \
  -H "Content-Type: application/json" \
  -d '{"cliente_id": "C001", "fecha_hora": "2026-11-23T15:20",
       "mensajes": ["Buenas, mándeme 2 fardos de kola 600, una caja de aceite",
                    "y 48 latas de energía max"]}'

curl http://localhost:8000/health
```

- `POST /v1/pedidos/interpretar` responde según el contrato del Anexo: 200 con el pedido,
  404 si el cliente no existe y 422 con el motivo si la solicitud es inválida.
- `GET /health` responde `{"estado": "ok"}`, o `{"estado": "degradado", "motivo": ...}` cuando
  MLflow no está disponible. La API sigue atendiendo pedidos aunque MLflow esté caído.

## Pruebas automatizadas

Las pruebas no llaman al modelo (usan interpretaciones fijas) y validan las reglas del negocio
contra las respuestas esperadas de `mensajes_dev.jsonl` y el contrato de la API:

```bash
docker compose exec api pytest -q
```

## Reproducir la evaluación

La evaluación corre los 84 casos publicados (`lab3/ejemplos/mensajes_dev.jsonl`) y los 20 casos
propios (`eval/casos_propios.jsonl`) contra uno o más modelos, registra cada ejecución en MLflow
(experimento `novadistribuidora-evaluacion`) y escribe los resultados en `evidencia/`:

```bash
docker compose exec api python -m eval.evaluar \
  --modelos anthropic/claude-haiku-5.5 openai/gpt-6-luna --hilos 1 --pausa 1.5
```

- `--hilos` y `--pausa` bajan el ritmo de solicitudes para no superar los límites de OpenRouter
  (las cuentas nuevas tienen un máximo de solicitudes por minuto en algunos modelos).
- Resultados: `evidencia/comparacion.csv`, `evidencia/comparacion.md` y
  `evidencia/detalle_<modelo>.csv` con la calificación de cada caso.
- En MLflow, cada modelo es una ejecución con sus métricas, y cada caso una traza con sus
  calificaciones.
- Capturas de MLflow en `evidencia/capturas/`: trazas de la API (`trazas.png`,
  `traza_detalle.png`), comparación de ejecuciones (`evaluacion_comparacion.png`) y calificación
  por caso (`evaluacion_casos.png`).

## Estructura

```
app/
  api.py            FastAPI: contrato del Anexo y /health
  asistente.py      Flujo: modelo → reglas del negocio → confirmación (con traza en MLflow)
  llm.py            Cadena de LangChain con OpenRouter y salida estructurada
  reglas.py         Reglas de politicas.md (unidades, agotados, descuentos, crédito, fechas)
  mensaje.py        Confirmación para el cliente a partir del pedido calculado
  modelos.py        Esquemas de la interpretación y de la respuesta
  datos.py          Carga de los archivos publicados
  observabilidad.py Trazas en MLflow sin bloquear la API
  config.py         Variables de entorno
eval/
  evaluar.py           Evaluación y comparación en MLflow
  casos_propios.jsonl  Casos de evaluación propios
tests/               Pruebas automatizadas (sin modelo)
evidencia/           Resultados de la comparación y capturas de MLflow
DECISIONES.md        Decisiones principales, alternativas y justificación
CLAUDE.md            Contexto para el agente de programación
```
