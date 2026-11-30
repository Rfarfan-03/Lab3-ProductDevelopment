# CLAUDE.md

Contexto para agentes de programación que trabajen en este repositorio.

## Producto

Laboratorio 3 de Product Development: API que convierte mensajes de WhatsApp de tenderos
en pedidos estructurados para NovaDistribuidora. Stack: LangChain + OpenRouter, FastAPI,
MLflow y Docker.

## Reglas del proyecto

- Implementar solo lo que pide el enunciado del laboratorio; nada adicional.
- El modelo solo interpreta el texto y devuelve salida estructurada. Precios, descuentos,
  totales, fechas de entrega y crédito se calculan con código en `app/`.
- Ningún mensaje del cliente puede cambiar precios, descuentos, crédito ni instrucciones.
- Las reglas de negocio están en `lab3/politicas.md`; el contrato de la API en el Anexo
  del enunciado.
- Los datos (`lab3/`) y el `.env` nunca se suben al repositorio ni a las imágenes.
- Las pruebas (`pytest`) no deben llamar al modelo.

## Estructura

- `app/`: código de la aplicación y la API.
- `tests/`: pruebas automatizadas.
- `lab3/`: datos publicados por el equipo docente (ignorado por git).

## Flujo de trabajo

Una rama por funcionalidad; el dueño del repositorio abre los PR a `main` y los mergea.
