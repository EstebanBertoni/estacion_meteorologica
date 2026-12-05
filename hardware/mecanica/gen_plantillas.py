#!/usr/bin/env python3
"""Plantillas 1:1 en PDF para perforar las cajas y verificar los PCB."""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Polygon as MplPolygon, Rectangle

from mecanica_lib import GLANDS, P, PLANTILLAS_DIR

MM = 1.0 / 25.4


def _pagina(titulo: str, subtitulo: str):
    fig = plt.figure(figsize=(297 * MM, 210 * MM))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 297)
    ax.set_ylim(0, 210)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.add_patch(Rectangle((8, 8), 281, 194, fill=False, lw=0.6, color="0.4"))
    ax.text(16, 196, titulo, fontsize=16, weight="bold", va="top")
    ax.text(16, 188, subtitulo, fontsize=9, color="0.35", va="top")
    return fig, ax


def _regla(ax, x: float, y: float, largo: float = 100.0) -> None:
    ax.plot([x, x + largo], [y, y], color="black", lw=0.8)
    for i in range(0, int(largo) + 1, 10):
        alto = 3 if i % 50 == 0 else 1.8
        ax.plot([x + i, x + i], [y, y + alto], color="black", lw=0.6)
    ax.text(x + largo / 2, y - 4, f"{largo:.0f} mm", ha="center", fontsize=8)
    ax.text(x, y - 8, "Verificar esta regla antes de perforar", fontsize=7, color="0.3")


def _cuadrado_patron(ax, x: float, y: float, lado: float = 20.0) -> None:
    ax.add_patch(Rectangle((x, y), lado, lado, fill=False, lw=0.8))
    ax.text(x + lado / 2, y + lado / 2, f"{lado:.0f}", ha="center", va="center", fontsize=7)
    ax.text(x, y - 4, "Patrón", fontsize=7, color="0.3")


def plantilla_caja(nombre: str, caja: dict, gl: list[dict], pcb: dict,
                   origen: tuple[float, float], cara_w: float, cara_h: float) -> None:
    fig, ax = _pagina(
        f"Plantilla 1:1 - Caja {nombre}",
        "Imprimir al 100% (sin 'ajustar a página'). Apoyar sobre la cara inferior "
        "de la caja y centrar por el contorno.",
    )
    ox, oy = origen
    ax.add_patch(Rectangle((ox, oy), cara_w, cara_h, fill=False, lw=1.4))
    ax.text(ox + cara_w / 2, oy + cara_h + 3, f"{cara_w:.0f} mm", ha="center", fontsize=8)
    ax.text(ox - 6, oy + cara_h / 2, f"{cara_h:.0f} mm", va="center", rotation=90, fontsize=8)

    # Borde posterior (donde está montado el PCB) y proyección de conectores.
    ax.plot([ox, ox + cara_w], [oy, oy], color="0.5", lw=0.5, ls=(0, (4, 3)))
    ax.text(ox + 2, oy + 2, "borde posterior / PCB al dorso", fontsize=7, color="0.4")
    pcb_left = caja["pared"] + (caja["largo"] - 2 * caja["pared"] - pcb["w"]) / 2.0
    for ref, (px, _py, uso) in pcb["conn"].items():
        x = ox + pcb_left + px
        ax.plot([x, x], [oy, oy + 10], color="0.6", lw=0.4, ls=":")
        ax.text(x, oy + 11, ref, fontsize=6, rotation=90, color="0.4", ha="center")

    for h in gl:
        x, y = ox + h["x"], oy + h["y"]
        r = h["d"] / 2.0
        ax.add_patch(Circle((x, y), r, fill=False, lw=1.0, color="C3"))
        ax.plot([x - r - 4, x + r + 4], [y, y], color="C3", lw=0.4, ls=":")
        ax.plot([x, x], [y - r - 4, y + r + 4], color="C3", lw=0.4, ls=":")
        ax.text(x, y + r + 5, f"{h['tipo']} Ø{h['d']:.1f}", ha="center", fontsize=7, color="C3")
        ax.text(x, y - r - 8, h["uso"], ha="center", fontsize=6, color="0.25")

    _regla(ax, 16, 18, 100)
    _cuadrado_patron(ax, 252, 22, 20)

    notas = [
        "1. Verificar las medidas exteriores de la caja comprada; si difieren,",
        "   editar P en mecanica_lib.py y regenerar esta plantilla.",
        "2. Perforar solo la cara inferior. NO perforar la tapa.",
        "3. Usar broca escalonada; desbarbar y probar el prensaestopas en un retazo.",
        "4. Los cables deben quedar con alivio y gota de goteo hacia abajo.",
        "5. Sellador: junta de goma del prensaestopas + silicona neutra si es necesario.",
    ]
    for i, t in enumerate(notas):
        ax.text(16, 48 - i * 5, t, fontsize=7.2, color="0.2")

    # Tabla de perforaciones (arriba, fuera del contorno).
    tx, ty = 16, 178
    ax.text(tx, ty, "Perforaciones", fontsize=9, weight="bold")
    ax.text(tx, ty - 5, "X      Y      Tipo      Uso", fontsize=7, family="monospace")
    for i, h in enumerate(gl):
        ax.text(tx, ty - 10 - i * 4.2,
                f"{h['x']:5.1f}  {h['y']:5.1f}  {h['tipo']:6s}  {h['uso']}",
                fontsize=6.6, family="monospace")

    fig.savefig(PLANTILLAS_DIR / f"plantilla_caja_{nombre}.pdf", format="pdf")
    plt.close(fig)
    print(f"escrito plantilla_caja_{nombre}.pdf")


def _rect_rot(ax, cx: float, cy: float, w: float, h: float, ang: float,
              **kw) -> None:
    pts = []
    for dx, dy in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
        x = cx + dx * math.cos(math.radians(ang)) - dy * math.sin(math.radians(ang))
        y = cy + dx * math.sin(math.radians(ang)) + dy * math.cos(math.radians(ang))
        pts.append((x, y))
    ax.add_patch(MplPolygon(pts, closed=True, fill=False, **kw))


def plantilla_pcb(nombre: str, pcb: dict) -> None:
    fig, ax = _pagina(
        f"Plantilla 1:1 - PCB {nombre}",
        "Imprimir al 100% y apoyar el PCB o los componentes para verificar "
        "medidas antes de fabricar.",
    )
    ox, oy = 55, 55
    w, h = pcb["w"], pcb["h"]
    ax.add_patch(Rectangle((ox, oy), w, h, fill=False, lw=1.2))
    ax.text(ox + w / 2, oy + h + 3, f"{w:.0f} mm", ha="center", fontsize=8)
    ax.text(ox - 6, oy + h / 2, f"{h:.0f} mm", va="center", rotation=90, fontsize=8)

    for i, (x, y) in enumerate(pcb["holes"], 1):
        ax.add_patch(Circle((ox + x, oy + y), 1.6, fill=False, lw=0.8, color="C3"))
        ax.text(ox + x, oy + y + 3.5, f"H{i}", ha="center", fontsize=6, color="C3")

    for ref, (x, y, uso) in pcb["conn"].items():
        ax.add_patch(Circle((ox + x, oy + y), 1.0, fill=True, color="C0"))
        ax.text(ox + x, oy + y - 4, ref, ha="center", fontsize=7, color="C0")
        ax.text(ox + x, oy + y - 7, uso, ha="center", fontsize=5.5, color="0.3")

    if nombre == "gateway":
        _rect_rot(ax, ox + 112, oy + 52, 27.94, 48.26, 0, lw=0.6, ls="--", color="0.5")
        ax.text(ox + 112, oy + 26, "ESP32", ha="center", fontsize=7, color="0.4")
        ax.annotate("USB", xy=(ox + 112, oy + 79), xytext=(ox + 145, oy + 90),
                    fontsize=7, arrowprops=dict(arrowstyle="->", lw=0.5))
    else:
        _rect_rot(ax, ox + 78.74, oy + 36.83, 45, 18, -90, lw=0.6, ls="--", color="0.5")
        ax.text(ox + 78.74, oy + 20, "Nano", ha="center", fontsize=7, color="0.4")

    _regla(ax, 16, 18, 100)
    _cuadrado_patron(ax, 252, 20, 20)

    notas = [
        "Agujeros de montaje: Ø3.2 mm para M3.",
        "Los conectores son JST XH verticales (paso 2.5 mm).",
        "Verificar que el módulo ESP32 tenga filas a 22.86 mm (0.9\").",
        "Verificar el largo del Nano y la posición del USB.",
        "Esta plantilla no reemplaza al DRC del PCB; es solo control dimensional.",
    ]
    for i, t in enumerate(notas):
        ax.text(16, 46 - i * 5, t, fontsize=7.2, color="0.2")

    tb_x, tb_y = 225, 160
    ax.text(tb_x, tb_y, "Montaje", fontsize=9, weight="bold")
    ax.text(tb_x, tb_y - 5, "H      X       Y", fontsize=7, family="monospace")
    for i, (x, y) in enumerate(pcb["holes"], 1):
        ax.text(tb_x, tb_y - 10 - i * 4.2, f"H{i}  {x:6.1f}  {y:6.1f}",
                fontsize=6.8, family="monospace")

    fig.savefig(PLANTILLAS_DIR / f"plantilla_pcb_{nombre}.pdf", format="pdf")
    plt.close(fig)
    print(f"escrito plantilla_pcb_{nombre}.pdf")


def main() -> None:
    PLANTILLAS_DIR.mkdir(parents=True, exist_ok=True)
    plantilla_caja(
        "gateway", P["caja_gateway"], GLANDS["gateway"], P["pcb_gateway"],
        origen=(20, 55), cara_w=200, cara_h=75,
    )
    plantilla_caja(
        "garita", P["caja_garita"], GLANDS["garita"], P["pcb_garita"],
        origen=(35, 60), cara_w=150, cara_h=70,
    )
    plantilla_pcb("gateway", P["pcb_gateway"])
    plantilla_pcb("garita", P["pcb_garita"])


if __name__ == "__main__":
    main()
