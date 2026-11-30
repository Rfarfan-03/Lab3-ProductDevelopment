"""Esquemas de la interpretación del modelo y de la respuesta del pedido."""

from typing import Literal

from pydantic import BaseModel, Field

Motivo = Literal[
    "producto_ambiguo",
    "producto_no_existe",
    "agotado_sin_sustituto",
    "cantidad_no_convertible",
    "credito_excedido",
]
Estado = Literal["confirmado", "requiere_revision", "fuera_de_alcance"]


# --- Salida estructurada que produce el modelo -------------------------------------------

class ItemInterpretado(BaseModel):
    texto: str = Field(description="Fragmento del mensaje que menciona el producto.")
    skus: list[str] = Field(
        description=(
            "SKU del catálogo a los que puede corresponder el texto. Uno si es claro, "
            "varios si es ambiguo, vacío si la distribuidora no lo vende."
        )
    )
    cantidad: int | None = Field(
        description="Cantidad tal como la dice el cliente; null si no la menciona."
    )
    unidad: Literal["unidad_venta", "unidad_suelta", "docena"] = Field(
        description=(
            "unidad_venta si habla de fardos, cajas, displays, quintales o no dice unidad; "
            "unidad_suelta si pide botellas, latas, bolsas u otras unidades individuales; "
            "docena si pide docenas."
        )
    )
    accion: Literal["agregar", "corregir", "quitar"] = Field(
        description=(
            "agregar para pedir el producto; corregir si el cliente cambia explícitamente "
            "una cantidad ya pedida; quitar si pide eliminar el producto."
        )
    )


class Interpretacion(BaseModel):
    es_pedido: bool = Field(description="true si los mensajes contienen un pedido.")
    lo_de_siempre: bool = Field(
        description="true si el cliente pide 'lo de siempre' o una expresión similar."
    )
    items: list[ItemInterpretado]


# --- Respuesta del servicio --------------------------------------------------------------

class Linea(BaseModel):
    sku: str
    cantidad: int
    precio_unitario: float
    descuento_pct: float
    subtotal: float


class Sustitucion(BaseModel):
    sku_solicitado: str
    sku_entregado: str
    cantidad: int


class Pendiente(BaseModel):
    motivo: Motivo
    texto: str
    opciones: list[str]


class Pedido(BaseModel):
    cliente_id: str
    estado: Estado
    lineas: list[Linea]
    total: float
    fecha_entrega: str | None
    sustituciones: list[Sustitucion]
    pendientes: list[Pendiente]
    motivos_revision: list[Motivo]
    mensaje_cliente: str = ""
