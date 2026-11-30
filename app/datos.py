"""Carga de los archivos publicados (catálogo, alias, escalas, clientes e historial)."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pandas as pd

from app import config


@dataclass(frozen=True)
class Producto:
    sku: str
    nombre: str
    marca: str
    categoria: str
    presentacion: str
    unidad_venta: str
    unidades_por_empaque: int
    precio: float
    disponible: bool
    sustituto_sku: str | None


@dataclass(frozen=True)
class Cliente:
    cliente_id: str
    nombre_tienda: str
    propietario: str
    dias_visita: tuple[str, ...]
    limite_credito: float
    saldo_pendiente: float


@dataclass(frozen=True)
class EscalaDescuento:
    categoria: str
    cantidad_minima: int
    descuento_pct: float


class Datos:
    def __init__(self, data_dir: str | Path):
        base = Path(data_dir) / "datos"
        productos = pd.read_parquet(base / "productos.parquet")
        sinonimos = pd.read_parquet(base / "sinonimos.parquet")
        escala = pd.read_parquet(base / "precios_escala.parquet")
        clientes = pd.read_parquet(base / "clientes.parquet")
        self.historial = pd.read_parquet(base / "historial_pedidos.parquet")

        self.productos: dict[str, Producto] = {
            r.sku: Producto(
                sku=r.sku,
                nombre=r.nombre,
                marca=r.marca,
                categoria=r.categoria,
                presentacion=r.presentacion,
                unidad_venta=r.unidad_venta,
                unidades_por_empaque=int(r.unidades_por_empaque),
                precio=float(r.precio),
                disponible=bool(r.disponible),
                sustituto_sku=r.sustituto_sku if isinstance(r.sustituto_sku, str) else None,
            )
            for r in productos.itertuples()
        }
        self.sinonimos: dict[str, list[str]] = (
            sinonimos.groupby("sku")["alias"].apply(list).to_dict()
        )
        self.escala: list[EscalaDescuento] = [
            EscalaDescuento(r.categoria, int(r.cantidad_minima), float(r.descuento_pct))
            for r in escala.itertuples()
        ]
        self.clientes: dict[str, Cliente] = {
            r.cliente_id: Cliente(
                cliente_id=r.cliente_id,
                nombre_tienda=r.nombre_tienda,
                propietario=r.propietario,
                dias_visita=tuple(d.strip() for d in r.dias_visita.split(",")),
                limite_credito=float(r.limite_credito),
                saldo_pendiente=float(r.saldo_pendiente),
            )
            for r in clientes.itertuples()
        }

    def ultimo_pedido_entregado(self, cliente_id: str) -> list[tuple[str, int]]:
        """Líneas (sku, cantidad) del último pedido con estado `entregado` del cliente."""
        h = self.historial[
            (self.historial.cliente_id == cliente_id) & (self.historial.estado == "entregado")
        ]
        if h.empty:
            return []
        ultimo = h.sort_values(["fecha_entrega", "pedido_id"]).iloc[-1].pedido_id
        lineas = h[h.pedido_id == ultimo]
        return [(r.sku, int(r.cantidad)) for r in lineas.itertuples()]


@lru_cache
def obtener_datos() -> Datos:
    return Datos(config.DATA_DIR)
