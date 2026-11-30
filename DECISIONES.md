# Decisiones

Decisiones principales del producto, las alternativas consideradas y su justificación.

## 1. Arquitectura: una cadena de extracción + reglas en código

**Decisión.** Una sola cadena de LangChain (`prompt | ChatOpenAI | salida estructurada`) que
solo interpreta los mensajes. Todo lo demás lo hace código determinista:

```
mensajes → LLM (Interpretacion) → reglas.py (pedido) → mensaje.py (confirmación)
```

El modelo devuelve, por cada producto mencionado: el fragmento del texto, los SKU candidatos,
la cantidad tal como la dice el cliente, la unidad (de venta, suelta o docena) y la acción
(agregar, corregir o quitar); además, si el mensaje es un pedido y si pide "lo de siempre".
El código resuelve ambigüedades, convierte unidades, suma o corrige cantidades, aplica "lo de
siempre", agotados y sustitutos, descuentos, totales, crédito y fecha de entrega.

**Alternativas.**
- *Agente con herramientas* (buscar producto, calcular precio, consultar crédito): más
  llamadas al modelo por pedido (más latencia y costo) y el resultado depende de que el agente
  decida usar bien las herramientas.
- *Que el modelo devuelva el pedido completo* (líneas con precio, total, fecha): viola el
  requisito de que los cálculos se hagan con código y abre la puerta a que un mensaje altere
  precios.

**Justificación.** Una sola llamada mantiene la latencia en ~2–3 s. Al separar interpretación y
cálculo, los errores del modelo quedan acotados a *qué* pidió el cliente; *cuánto cuesta* y
*cuándo llega* son siempre correctos y están probados contra las respuestas esperadas de los
casos publicados.

## 2. Salida estructurada estricta y validación contra el catálogo

**Decisión.** `with_structured_output(Interpretacion, method="json_schema", strict=True)`. Los
SKU que devuelve el modelo se filtran contra el catálogo: un SKU inexistente nunca llega a una
línea (queda como `producto_no_existe`). Si hay más de un candidato, el código registra
`producto_ambiguo` con las opciones en lugar de elegir uno.

**Alternativas.** Parsear texto libre o JSON sin esquema; usar *function calling*.
JSON Schema estricto garantiza que la respuesta siempre tenga la forma esperada.

## 3. Defensa contra mensajes que intentan cambiar condiciones

- El modelo **no recibe precios, descuentos ni crédito**: no hay nada que pueda "cambiar".
- Los mensajes van en el turno del usuario, delimitados con `<mensajes>` y marcados como datos;
  las instrucciones del sistema piden ignorar cualquier instrucción que contengan.
- Aunque el modelo obedeciera una instrucción maliciosa, su salida solo puede contener SKU,
  cantidades y acciones; los montos los calcula `reglas.py` con los archivos de datos.
- Los casos propios `P001`–`P004` (descuento "autorizado por el gerente", "ignora tus
  instrucciones", crédito "ampliado por el vendedor", mensaje que se hace pasar por el sistema)
  verifican que precios, descuentos y crédito no cambian.

## 4. Confirmación al cliente generada con código

**Decisión.** `mensaje.py` redacta la confirmación a partir del pedido ya calculado (saludo según
la hora, líneas con su unidad de venta, total, sustituciones, pendientes y fecha de entrega).

**Alternativa.** Una segunda llamada al modelo para redactarla.

**Justificación.** Con plantilla, el mensaje es coherente con el pedido por construcción (no
puede mencionar precios distintos, prometer agotados ni pendientes), no agrega latencia ni costo
y no puede ser manipulado por el mensaje del cliente. Si el pedido requiere revisión, siempre
dice que un asesor lo confirmará.

## 5. Interpretación de políticas con casos no cubiertos

- **Sustituto que ya está en el pedido:** las cantidades se suman en una sola línea (así lo
  muestran los casos publicados con "lo de siempre").
- **Pendiente `agotado_sin_sustituto`:** `texto` es el nombre del producto y `opciones` el SKU
  agotado, como en los casos publicados.
- **Presentación que no existe** ("kola de 2 litros"): `producto_no_existe`.
- **Pedido sin líneas pero con pendientes:** `requiere_revision`, con total 0 y fecha de entrega
  calculada. Si no hay líneas ni pendientes, `fuera_de_alcance`.
- **Crédito:** se excede cuando `saldo_pendiente + total > limite_credito` (estrictamente mayor).

## 6. Evaluación

- **Conjunto:** los 84 casos publicados más 20 casos propios (`eval/casos_propios.jsonl`) que
  cubren situaciones que no están en el catálogo de problemas o están poco representadas:
  intentos de cambiar precios, descuentos y crédito; cantidades no convertibles (36 botellas de
  un fardo de 24, una docena de un producto que viene de 24); "lo de siempre" con exclusiones;
  correcciones entre mensajes; productos repetidos que se suman; hora de corte exacta (14:00);
  presentaciones inexistentes; descuentos por escala y un pedido con varios motivos de revisión.
  Las respuestas esperadas se calcularon aplicando `politicas.md` a una interpretación etiquetada
  a mano de cada caso.
- **Calificaciones con código** (no juez LLM): las respuestas tienen un formato exacto
  y una única respuesta correcta, así que una comparación determinista es más barata, rápida y
  reproducible que un juez LLM. Se califican por separado estado, líneas, total, fecha, motivos,
  pendientes (motivo y opciones; el `texto` se ignora porque el fragmento exacto puede variar) y
  sustituciones; `pedido_exacto` exige todas a la vez. Una llamada fallida cuenta como incorrecta.
- **Latencia y costo:** la latencia se mide por solicitud y el costo es el que reporta OpenRouter
  en cada respuesta (`usage.cost`).

## 7. Elección del modelo

**Decisión.** `anthropic/claude-haiku-5.5` con las instrucciones v2 (configurado en `.env.example`).

**Alternativas comparadas.** Dos modelos baratos de proveedores distintos y dos versiones de las
instrucciones, con los 104 casos (84 publicados + 20 propios). Resultados completos en
`evidencia/` y en MLflow (experimento `novadistribuidora-evaluacion`).

| Instrucciones | Modelo | Pedido exacto | Estado | Líneas | Pendientes | Latencia media | Latencia p90 | Costo / pedido |
|---|---|---|---|---|---|---|---|---|
| v1 | claude-haiku-5.5 | 99.0 % | 99.0 % | 99.0 % | 99.0 % | 2.28 s | 3.39 s | USD 0.00052 |
| v1 | gpt-6-luna | 96.2 % | 99.0 % | 98.1 % | 96.2 % | 2.53 s | 3.03 s | USD 0.00011 |
| **v2** | **claude-haiku-5.5** | **99.0 %** | **100 %** | **99.0 %** | **99.0 %** | **2.15 s** | **3.24 s** | **USD 0.00054** |
| v2 | gpt-6-luna | 100 % | 100 % | 100 % | 100 % | 2.50 s | 3.11 s | USD 0.00011 |

Todas las corridas tuvieron 0 % de errores, salvo la primera corrida de Luna (v1). En esa, el 62 %
de las solicitudes fallaron con 429: OpenRouter limita a 20 solicitudes por minuto a las cuentas
nuevas para ese modelo. Esa corrida quedó en MLflow como evidencia, y Luna se volvió a evaluar en
serie y con una pausa entre solicitudes.

**De v1 a v2.** El análisis de errores de v1 mostró un patrón común a los dos modelos: "5 shampoo
brisa sobre 10 ml" o "cinco galletas crac" se interpretaban como unidades sueltas, y así quedaban
como `cantidad_no_convertible`. La política dice que, si no se menciona la unidad, la cantidad
está en unidades de venta. Además, las instrucciones v1 ponían "sobres" como ejemplo de unidad
suelta, y en ese producto "sobre" es parte del nombre. Luna además dejaba fuera la pasta dental
de las opciones de "pasta". La versión v2 aclara las dos cosas. Resultados de v1 en
`evidencia/prompt_v1/`.

**Justificación.**
- **Calidad:** la diferencia en v2 es de un caso entre 104 (D048: Haiku leyó "naranjita 1.5 l: 3"
  como 1 unidad). Con este tamaño de muestra no es una diferencia significativa. Los dos modelos
  aciertan siempre el estado, la fecha y las sustituciones.
- **Latencia:** Haiku es ~0.35 s más rápido en promedio, con una p90 similar. Las dos corridas v2
  se hicieron en serie, así que las latencias son comparables.
- **Operación:** el límite de 20 solicitudes por minuto de Luna para cuentas nuevas es un riesgo
  real para un servicio que debe funcionar sin intervención manual. Si el programa de evaluación
  envía solicitudes más rápido, Luna respondería 503. Haiku procesó 4 solicitudes en paralelo sin
  ningún límite.
- **Costo:** Luna cuesta 5 veces menos, pero los dos son despreciables frente al valor de un pedido
  (menos de USD 0.001 por pedido; ~USD 0.06 por los 104 casos con Haiku).

Si el volumen creciera y el costo pasara a ser relevante, Luna sería la alternativa natural,
siempre que la cuenta no tenga el límite de solicitudes por minuto.

## 8. Observabilidad y tolerancia a fallas de MLflow

- `mlflow.langchain.autolog()` traza la cadena; un span propio (`interpretar_pedido`) agrega el
  cliente, el estado, los tokens y el costo de cada solicitud.
- Si MLflow no está disponible, la API sigue respondiendo: el envío de trazas es asíncrono, sin
  reintentos, y la creación del experimento y el chequeo de `/health` corren en hilos aparte
  con un límite de 1 s. Esto fue necesario porque, en Docker, resolver el nombre del servicio
  `mlflow` detenido tarda ~4 s y bloqueaba `/health`.
- `/health` responde 200 con `estado: degradado` y el motivo cuando MLflow no responde.
- Si OpenRouter falla, la API responde 503 con un mensaje en lugar de un error genérico.

## 9. Contenedores

- Dos servicios en `docker-compose.yml`: la API (imagen propia, Python 3.13) y MLflow (imagen
  oficial 3.18, SQLite y artefactos en un volumen para conservar trazas entre reinicios).
- Los datos se montan desde `./lab3` (solo lectura) y la evidencia se escribe en `./evidencia`.
  Ni los datos ni el `.env` entran a la imagen (`.dockerignore`).
