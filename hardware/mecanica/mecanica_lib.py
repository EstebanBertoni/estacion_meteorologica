#!/usr/bin/env python3
"""Parámetros y utilidades comunes de la mecánica de la estación."""

from __future__ import annotations

import json
import math
from pathlib import Path

import trimesh
from shapely.geometry import box as shapely_box
from trimesh.creation import box as mesh_box
from trimesh.creation import cylinder, extrude_polygon
from trimesh.transformations import rotation_matrix

HERE = Path(__file__).resolve().parent
STL_DIR = HERE / "stl"
PLANTILLAS_DIR = HERE.parent / "fabricacion" / "plantillas"
PLANOS_DIR = HERE.parent / "fabricacion" / "planos"

# ---------------------------------------------------------------------------
# Medidas base (mm). Si cambia la caja comprada, editar y regenerar.
# ---------------------------------------------------------------------------

P = {
    "caja_gateway": {"largo": 200.0, "alto": 120.0, "prof": 75.0, "pared": 5.0},
    "caja_garita": {"largo": 150.0, "alto": 100.0, "prof": 70.0, "pared": 5.0},
    "pcb_gateway": {
        "w": 160.0,
        "h": 100.0,
        "holes": [(6.0, 6.0), (154.0, 6.0), (6.0, 94.0), (154.0, 94.0)],
        "conn": {
            "J1": (14.0, 14.0, "Borna 5 V"),
            "J2": (132.0, 90.0, "Enlace Nano"),
            "J3": (140.0, 62.0, "I2C aux"),
            "U1": (112.0, 52.0, "ESP32"),
        },
    },
    "pcb_garita": {
        "w": 120.0,
        "h": 80.0,
        "holes": [(6.0, 6.0), (114.0, 6.0), (6.0, 74.0), (114.0, 74.0)],
        "conn": {
            "J1": (14.0, 10.0, "Enlace"),
            "J2": (40.0, 10.0, "DHT22"),
            "J3": (62.0, 10.0, "BMP180"),
            "J4": (86.0, 10.0, "BH1750"),
            "U1": (78.74, 36.83, "Nano"),
        },
    },
    # Garita meteorológica
    "garita": {
        "plato_d": 160.0,
        "plato_t": 3.0,
        "plato_hueco_d": 42.0,
        "plato_labio_h": 9.0,
        "plato_collar_h": 8.0,
        "n_platos": 7,
        "paso": 12.0,
        "separador_9": 9.0,
        "varilla_r": 65.0,
        "varilla_d": 3.4,
        "tapa_d": 170.0,
        "tapa_t": 4.0,
        "tapa_labio_h": 6.0,
        "camara_od": 41.6,
        "camara_id": 38.0,
        "camara_h": 77.0,
        "camara_base_z": 3.0,
        "brida_d": 60.0,
    },
    # Domo BH1750
    "domo": {
        "base_d": 76.0,
        "base_h": 26.0,
        "pared": 5.0,
        "ventana_d": 60.0,
        "ventana_t": 3.0,
        "aro_h": 6.0,
        "gland": "PG7",
        "gland_d": 12.5,
        "tornillo_aro": 3.4,
    },
    # Torre del domo (opcional, sobre la tapa de la garita)
    "torre": {
        "tubo": 20.0,
        "pared": 3.0,
        "alto": 100.0,
        "placa": 60.0,
        "placa_t": 12.0,
        "tornillo": 4.5,
        "paso_tornillo": 40.0,
    },
    # Bandejas de montaje de PCB
    "bandeja_gateway": {"w": 180.0, "h": 100.0, "t": 4.0, "pie": 3.0, "separador": 10.0},
    "bandeja_garita": {"w": 136.0, "h": 86.0, "t": 4.0, "pie": 3.0, "separador": 10.0},
    # Mastil de montaje (no se modela; fija la compra de abrazaderas)
    "mastil": {"diametro": 40.0, "altura": 2000.0, "altura_garita": 1500.0,
               "abrazaderas": 2},
}

# Taladros de las cajas (coordenadas sobre la cara inferior; origen en la
# esquina inferior izquierda de esa cara, mirando la caja de frente).
GLANDS = {
    "gateway": [
        {"x": 34.0, "y": 37.5, "d": 12.5, "tipo": "PG7", "uso": "Alimentación 5 V"},
        {"x": 152.0, "y": 37.5, "d": 15.2, "tipo": "PG9", "uso": "Enlace a garita"},
        {"x": 176.0, "y": 37.5, "d": 12.5, "tipo": "PG7", "uso": "I2C auxiliar (opcional)"},
    ],
    "garita": [
        {"x": 29.0, "y": 35.0, "d": 15.2, "tipo": "PG9", "uso": "Enlace al gateway"},
        {"x": 55.0, "y": 35.0, "d": 12.5, "tipo": "PG7", "uso": "DHT22"},
        {"x": 77.0, "y": 35.0, "d": 12.5, "tipo": "PG7", "uso": "BMP180"},
        {"x": 101.0, "y": 35.0, "d": 12.5, "tipo": "PG7", "uso": "BH1750 (domo)"},
    ],
}


def guardar_parametros() -> None:
    """Escribe parametros.json para dejar trazabilidad de las medidas."""
    HERE.mkdir(parents=True, exist_ok=True)
    data = {"parametros": P, "glándulas": GLANDS}
    (HERE / "parametros.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"escrito {HERE / 'parametros.json'}")


# ---------------------------------------------------------------------------
# Utilidades de geometría
# ---------------------------------------------------------------------------


def cyl(r: float, h: float, x: float = 0, y: float = 0, z: float = 0,
        sec: int = 64) -> trimesh.Trimesh:
    m = cylinder(radius=r, height=h, sections=sec)
    m.apply_translation([x, y, z + h / 2.0])
    return m


def cyl_x(r: float, h: float, x: float = 0, y: float = 0, z: float = 0,
          sec: int = 64) -> trimesh.Trimesh:
    """Cilindro con eje en X (para prensaestopas laterales)."""
    m = cylinder(radius=r, height=h, sections=sec)
    m.apply_transform(rotation_matrix(math.radians(90), [0, 1, 0]))
    m.apply_translation([x, y, z])
    return m


def tube(ro: float, ri: float, h: float, x: float = 0, y: float = 0,
         z: float = 0, sec: int = 64) -> trimesh.Trimesh:
    return diff(cyl(ro, h, x, y, z, sec), cyl(ri, h + 0.2, x, y, z - 0.1, sec))


def rbox(w: float, d: float, h: float, r: float = 0, x: float = 0,
         y: float = 0, z: float = 0) -> trimesh.Trimesh:
    poly = shapely_box(-w / 2.0, -d / 2.0, w / 2.0, d / 2.0)
    if r > 0:
        poly = poly.buffer(-r, resolution=16).buffer(r, resolution=16)
    m = extrude_polygon(poly, h)
    m.apply_translation([x, y, z])
    return m


def box_xyz(x0: float, y0: float, z0: float, x1: float, y1: float,
            z1: float) -> trimesh.Trimesh:
    m = mesh_box(extents=[x1 - x0, y1 - y0, z1 - z0])
    m.apply_translation([(x0 + x1) / 2.0, (y0 + y1) / 2.0, (z0 + z1) / 2.0])
    return m


def uni(*meshes: trimesh.Trimesh) -> trimesh.Trimesh:
    meshes = tuple(m for m in meshes if m is not None)
    if len(meshes) == 1:
        return meshes[0]
    return trimesh.boolean.union(meshes, engine="manifold")


def diff(base: trimesh.Trimesh, *cutters: trimesh.Trimesh) -> trimesh.Trimesh:
    cutters = tuple(c for c in cutters if c is not None)
    if not cutters:
        return base
    return trimesh.boolean.difference([base, *cutters], engine="manifold")


def slot_radial(angle_deg: float, radius: float, width: float, depth: float,
                z0: float, z1: float) -> trimesh.Trimesh:
    """Ranura vertical orientada radialmente (para la cámara de sensores)."""
    m = mesh_box(extents=[depth, width, z1 - z0])
    m.apply_translation([radius, 0, (z0 + z1) / 2.0])
    m.apply_transform(rotation_matrix(math.radians(angle_deg), [0, 0, 1]))
    return m


def rod_holes(z0: float, z1: float, radius: float = 65.0,
              angles: tuple[float, ...] = (45, 135, 225, 315),
              hole_r: float = 1.7) -> list[trimesh.Trimesh]:
    out = []
    for a in angles:
        x = radius * math.cos(math.radians(a))
        y = radius * math.sin(math.radians(a))
        out.append(cyl(hole_r, z1 - z0 + 0.4, x, y, z0 - 0.2, sec=32))
    return out


def guardar_stl(nombre: str, malla: trimesh.Trimesh) -> None:
    STL_DIR.mkdir(parents=True, exist_ok=True)
    if not malla.is_watertight:
        malla.process(validate=True)
        if not malla.is_watertight:
            malla.fill_holes()
    ruta = STL_DIR / f"{nombre}.stl"
    malla.export(ruta)
    # Verificar releyendo el archivo que realmente se entrega.
    malla = trimesh.load(ruta, force="mesh")
    bb = malla.bounds
    print(
        f"  {nombre:28s} {malla.volume/1000:8.1f} cm3  "
        f"{bb[1][0]-bb[0][0]:6.1f} x {bb[1][1]-bb[0][1]:6.1f} x "
        f"{bb[1][2]-bb[0][2]:6.1f} mm  "
        f"{'OK' if malla.is_watertight else 'NO CERRADA'}"
    )
