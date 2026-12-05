#!/usr/bin/env python3
"""Planos de conjunto (a escala) de la garita, el domo y las cajas.

Salida:
  hardware/fabricacion/planos/plano_garita.pdf   (2 páginas)
  hardware/fabricacion/planos/plano_domo.pdf
  hardware/fabricacion/planos/plano_cajas.pdf

Los planos son de referencia para el montaje: no sustituyen a las plantillas
1:1 de perforación ni al DRC del PCB.
"""

from __future__ import annotations

import math

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Circle, Rectangle

from mecanica_lib import GLANDS, P, PLANOS_DIR

MM = 1.0 / 25.4
A4 = (297.0, 210.0)


# ---------------------------------------------------------------------------
# Utilidades de dibujo
# ---------------------------------------------------------------------------

def pagina(titulo: str, subtitulo: str, escala: str, size=A4):
    fig = plt.figure(figsize=(size[0] * MM, size[1] * MM))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, size[0])
    ax.set_ylim(0, size[1])
    ax.set_aspect("equal")
    ax.axis("off")
    ax.add_patch(Rectangle((6, 6), size[0] - 12, size[1] - 12,
                           fill=False, lw=0.7, color="0.35"))
    ax.text(12, size[1] - 11, titulo, fontsize=15, weight="bold", va="top")
    ax.text(12, size[1] - 21.5, subtitulo, fontsize=8.5, color="0.35", va="top")
    ax.text(size[0] - 12, size[1] - 11, f"Escala {escala}", fontsize=9,
            ha="right", va="top")
    return fig, ax


def cota_h(ax, x0, x1, y, texto, off=4.0, color="0.15"):
    ax.annotate("", xy=(x0, y), xytext=(x1, y),
                arrowprops=dict(arrowstyle="<->", lw=0.5, color=color))
    ax.text((x0 + x1) / 2, y + off * 0.55, texto, ha="center", va="bottom",
            fontsize=6.5, color=color)


def cota_v(ax, x, y0, y1, texto, off=4.0, color="0.15"):
    ax.annotate("", xy=(x, y0), xytext=(x, y1),
                arrowprops=dict(arrowstyle="<->", lw=0.5, color=color))
    ax.text(x + off * 0.55, (y0 + y1) / 2, texto, ha="left", va="center",
            fontsize=6.5, color=color, rotation=90)


def linea(ax, x0, y0, x1, y1, **kw):
    ax.plot([x0, x1], [y0, y1], **kw)


def eje(ax, x0, y0, x1, y1):
    linea(ax, x0, y0, x1, y1, color="0.55", lw=0.4, ls=(0, (7, 2, 1, 2)))


def tabla(ax, x, y, titulo, filas, ancho, fs=6.3, paso=4.0):
    ax.text(x, y, titulo, fontsize=8.5, weight="bold")
    yy = y - 5.0
    for i, fila in enumerate(filas):
        xx = x
        for j, celda in enumerate(fila):
            ax.text(xx, yy, celda, fontsize=fs,
                    weight="bold" if i == 0 else "normal")
            xx += ancho[j]
        yy -= paso
    return yy


# ---------------------------------------------------------------------------
# Plano de la garita: página 1, vistas
# ---------------------------------------------------------------------------

def garita_vistas(pdf: PdfPages) -> None:
    fig, ax = pagina(
        "Conjunto garita meteorológica",
        "Pila de 7 platos, cámara de sensores, torre y domo BH1750. Medidas en mm.",
        "1:3",
    )
    E = 3.0

    def X(x):
        return 70 + x / E

    def Y(z):
        return 68 + (z + 3) / E

    g = P["garita"]
    ro = g["plato_d"] / 2.0
    rt = g["tapa_d"] / 2.0
    rh = g["plato_hueco_d"] / 2.0

    # Base (z=-3..0)
    ax.add_patch(Rectangle((X(-ro), Y(-3)), 2 * ro / E, 3 / E,
                           fc="0.88", ec="black", lw=0.7))
    ax.add_patch(Rectangle((X(-rh), Y(-3)), 2 * rh / E, 3 / E,
                           fc="white", ec="0.4", lw=0.5))

    # Cámara (brida 0..3 y tubo 3..80)
    ax.add_patch(Rectangle((X(-30), Y(0)), 60 / E, 3 / E,
                           fc="0.93", ec="0.35", lw=0.5))
    ax.add_patch(Rectangle((X(-20.8), Y(3)), 41.6 / E, 77 / E,
                           fc="none", ec="0.35", lw=0.6))
    ax.add_patch(Rectangle((X(-19), Y(3)), 38 / E, 77 / E,
                           fc="none", ec="0.35", lw=0.4, ls=":"))

    # Platos: 7, arrancan en z=12 y van cada 12 mm.
    for i in range(g["n_platos"]):
        z = 12 + i * g["paso"]
        ax.add_patch(Rectangle((X(-ro), Y(z)), 2 * ro / E, g["plato_t"] / E,
                               fc="0.97", ec="black", lw=0.55))
        ax.add_patch(Rectangle((X(-ro), Y(z - g["plato_labio_h"])),
                               2 * ro / E, g["plato_labio_h"] / E,
                               fc="none", ec="black", lw=0.45))
        ax.add_patch(Rectangle((X(-rh - 4), Y(z + g["plato_t"])),
                               2 * (rh + 4) / E,
                               g["plato_collar_h"] / E,
                               fc="none", ec="0.45", lw=0.4))

    # Tapa (z=96..100), torre y domo.
    ax.add_patch(Rectangle((X(-rt), Y(96)), 2 * rt / E, 4 / E,
                           fc="0.82", ec="black", lw=0.7))
    ax.add_patch(Rectangle((X(-rt), Y(90)), 2 * rt / E, 6 / E,
                           fc="none", ec="black", lw=0.5))
    ax.add_patch(Rectangle((X(-30), Y(100)), 60 / E, 12 / E,
                           fc="0.9", ec="black", lw=0.6))
    ax.add_patch(Rectangle((X(-10), Y(112)), 20 / E, 100 / E,
                           fc="none", ec="black", lw=0.6))
    ax.add_patch(Rectangle((X(-30), Y(212)), 60 / E, 12 / E,
                           fc="0.9", ec="black", lw=0.6))
    ax.add_patch(Rectangle((X(-38), Y(224)), 76 / E, 26 / E,
                           fc="0.93", ec="black", lw=0.6))
    ax.add_patch(Rectangle((X(-38), Y(250)), 76 / E, 6 / E,
                           fc="0.8", ec="black", lw=0.6))
    linea(ax, X(-30), Y(250), X(30), Y(250), color="0.2", lw=0.4, ls=":")
    ax.text(X(0), Y(237), "GY-302", ha="center", fontsize=6, color="0.25")
    ax.text(X(0), Y(105), "torre", ha="center", fontsize=6, color="0.25")

    for x in (-65, 65):
        linea(ax, X(x), Y(-3), X(x), Y(100), color="0.25", lw=0.9)

    eje(ax, X(0), Y(-8), X(0), Y(264))

    cota_v(ax, X(-98), Y(-3), Y(256), "259 mm total", off=-4)
    cota_v(ax, X(88), Y(0), Y(96), "96 mm pila", off=4)
    cota_v(ax, X(96), Y(100), Y(224), "124 mm torre", off=4)
    cota_v(ax, X(104), Y(224), Y(256), "32", off=4)
    cota_h(ax, X(-85), X(85), Y(-8), "Ø170 tapa", off=-4)
    cota_h(ax, X(-80), X(80), Y(2), "Ø160 plato", off=3)
    cota_h(ax, X(-19), X(19), Y(30), "Ø38 cámara", off=2.5)
    cota_h(ax, X(-34), X(34), Y(228), "Ø76", off=-4)
    linea(ax, X(-84), Y(12), X(-72), Y(12), color="0.4", lw=0.4)
    linea(ax, X(-84), Y(24), X(-72), Y(24), color="0.4", lw=0.4)
    cota_v(ax, X(-78), Y(12), Y(24), "12", off=-3)

    # Vista superior (1:5)
    ox, oy, R = 228, 166, 1.0 / 5.0

    def TX(x):
        return ox + x * R

    def TY(y):
        return oy + y * R

    ax.add_patch(Circle((ox, oy), 85 * R, fill=False, ec="black", lw=0.7))
    ax.add_patch(Circle((ox, oy), 80 * R, fill=False, ec="0.4", lw=0.5))
    ax.add_patch(Circle((ox, oy), 21 * R, fill=False, ec="0.5", lw=0.5))
    ax.add_patch(Rectangle((TX(-30), TY(-30)), 60 * R, 60 * R,
                           fill=False, ec="0.3", lw=0.6))
    ax.add_patch(Circle((ox, oy), 38 * R, fill=False, ec="0.5", lw=0.5))
    ax.add_patch(Circle((ox, oy), 20 * R, fill=False, ec="0.5", lw=0.4, ls=":"))
    for a in (45, 135, 225, 315):
        x = 65 * math.cos(math.radians(a))
        y = 65 * math.sin(math.radians(a))
        ax.add_patch(Circle((TX(x), TY(y)), 1.8 * R + 0.4, fc="0.35", ec="none"))
    ax.text(ox, TY(-100), "Vista superior (1:5)", ha="center", fontsize=7.5,
            weight="bold")
    cota_h(ax, TX(-85), TX(85), TY(-116), "Ø170", off=-3.5)
    ax.text(TX(0), TY(64), "Ø76 domo", ha="center", fontsize=5.6, color="0.25")
    ax.text(TX(0), TY(-30), "Ø42", ha="center", fontsize=5.6, color="0.25")
    ax.text(TX(46), TY(48), "4 varillas\nM3 r=65", fontsize=5.5, color="0.25")

    notas = [
        "Montaje de abajo hacia arriba:",
        "1. Base + placa adaptadora de mástil (4 x M4).",
        "2. Cámara de sensores sobre la brida; malla antiinsectos.",
        "3. Separadores de 12 mm, primer plato y 6 niveles de 9 mm.",
        "4. Tapa Ø170, torre y domo BH1750.",
        "5. Varillas M3 de 110 mm pasantes; tuercas inox.",
        "La cámara queda centrada y sobresale 80 mm de la base.",
        "Las ranuras de la cámara se orientan al norte.",
    ]
    for i, t in enumerate(notas):
        ax.text(14, 46 - i * 4.2, t, fontsize=6.4, color="0.2",
                weight="bold" if i == 0 else "normal")

    pdf.savefig(fig)
    plt.close(fig)


# ---------------------------------------------------------------------------
# Plano de la garita: página 2, piezas y secuencia
# ---------------------------------------------------------------------------

def garita_piezas(pdf: PdfPages) -> None:
    fig, ax = pagina(
        "Garita: piezas y secuencia de montaje",
        "Cantidades por garita. Imprimir en ASA o PETG blanco, 4 paredes, "
        "25 % de relleno, 0.2 mm de capa.",
        "-",
    )

    filas = [
        ("Pieza (STL)", "Cant.", "Función / nota"),
        ("garita_base", "1", "Base Ø160 con paso central y 4 M4 a la placa de mástil"),
        ("garita_camara", "1", "Cámara Ø38 interior, brida Ø60 y ranuras de ventilación"),
        ("garita_plato", "7", "Platos Ø160 con faldón y collar; hueco central Ø42"),
        ("garita_separador_12", "4", "Primer tramo base → primer plato"),
        ("garita_separador_9", "28", "6 niveles entre platos + tapa (7 juegos de 4)"),
        ("garita_tapa", "1", "Tapa Ø170 con falda; 4 agujeros para la torre"),
        ("torre_base", "1", "Placa 60x60 sobre la tapa (4 x M4)"),
        ("torre_tubo", "1", "Tubo 20x20x100; encolar a base y tapa"),
        ("torre_tapa", "1", "Placa 60x60; recibe el domo (4 x M4)"),
        ("domo_base + domo_aro", "1+1", "Domo BH1750, ventana Ø60 y difusor PTFE"),
        ("placa_adaptador_mastil", "1", "Interfaz 140x90 para 2 abrazaderas U M8"),
        ("Varilla M3 inox", "4", "110 mm, tuercas y arandelas inox"),
        ("Tornillería M4 inox", "12", "Torre y domo (8) + base a placa de mástil (4)"),
        ("Tornillería M3 inox", "4", "Aro del domo: 4 autorroscantes"),
        ("Mástil Ø40 mm", "1", "2 m; garita a 1.5 m; 2 abrazaderas U M8"),
    ]
    tabla(ax, 14, 176, "Lista de piezas", filas,
          ancho=(52, 12, 125), fs=7.0, paso=6.4)

    pasos = [
        "Secuencia de montaje",
        "1. Imprimir todas las piezas y quitar rebabas. Probar que las varillas M3 entren sin forzar.",
        "2. Atornillar la placa adaptadora de mástil a la base (4 M4) y fijarla al mástil Ø40 con 2 abrazaderas U M8.",
        "3. Colocar la malla antiinsectos en la brida de la cámara y atornillar la cámara a la base.",
        "4. Pasar las varillas M3 por la base y ensartar: separador 12, plato, 6 x (separador 9 + plato).",
        "5. Antes de cerrar, montar los soportes de DHT22 y BMP180 dentro de la cámara y pasar los cables.",
        "6. Colocar la tapa, el último separador de 9 mm y ajustar las tuercas en cruz, sin apretar de más.",
        "7. Atornillar torre_base a la tapa; encolar el tubo; atornillar torre_tapa.",
        "8. Fijar el domo a la torre con 4 M4 desde el interior del domo y tuercas por debajo.",
        "9. Verificar la verticalidad de la cámara, la orientación al norte y la ausencia de sombras sobre el domo.",
        "10. Pasar el cable del domo por el PG7 con gota de goteo y conectar al bus I2C de la garita.",
    ]
    for i, t in enumerate(pasos):
        ax.text(14, 64 - i * 4.8, t, fontsize=7.0,
                weight="bold" if i == 0 else "normal", color="0.15")

    ax.text(14, 14,
            "Tolerancias: los agujeros de varilla son Ø3.4 mm; los de M4, Ø4.5 mm. "
            "Si la impresora cierra los agujeros, taladrar con la broca nominal.",
            fontsize=6.6, color="0.35")

    pdf.savefig(fig)
    plt.close(fig)


def plano_garita() -> None:
    with PdfPages(PLANOS_DIR / "plano_garita.pdf") as pdf:
        garita_vistas(pdf)
        garita_piezas(pdf)
    print("escrito plano_garita.pdf (2 páginas)")


# ---------------------------------------------------------------------------
# Plano del domo
# ---------------------------------------------------------------------------

def plano_domo() -> None:
    fig, ax = pagina(
        "Conjunto domo BH1750",
        "Base estanca, ventana acrílica, aro de apriete, difusor PTFE y prensaestopas PG7. "
        "Vistas a escala 1:1.",
        "1:1",
    )
    d = P["domo"]
    ro = d["base_d"] / 2.0
    bx, by = 58, 96

    def X(x):
        return bx + x

    def Y(z):
        return by + z

    # Sección de la base: paredes, piso, asiento, ventana y aro.
    ax.add_patch(Rectangle((X(-ro), Y(0)), 5, 26, fc="0.92", ec="black", lw=0.6))
    ax.add_patch(Rectangle((X(ro - 5), Y(0)), 5, 26, fc="0.92", ec="black", lw=0.6))
    ax.add_patch(Rectangle((X(-ro), Y(0)), 2 * ro, 6, fc="0.92", ec="black", lw=0.6))
    ax.add_patch(Rectangle((X(-33), Y(20)), 5, 3, fc="0.88", ec="black", lw=0.5))
    ax.add_patch(Rectangle((X(28), Y(20)), 5, 3, fc="0.88", ec="black", lw=0.5))
    ax.add_patch(Rectangle((X(-30), Y(23)), 60, 3, fc="none", ec="C0", lw=0.7))
    ax.add_patch(Rectangle((X(-38), Y(26)), 10, 6, fc="0.8", ec="black", lw=0.6))
    ax.add_patch(Rectangle((X(28), Y(26)), 10, 6, fc="0.8", ec="black", lw=0.6))
    # Prensaestopas lateral.
    ax.add_patch(Rectangle((X(ro - 1), Y(9)), 7, 12, fc="0.85", ec="black", lw=0.5))
    ax.add_patch(Rectangle((X(ro + 6), Y(11)), 4, 8, fc="0.7", ec="black", lw=0.5))
    ax.text(X(ro + 13), Y(15), "PG7", fontsize=6, color="0.25", va="center")
    # Plataforma, GY-302, difusor y desecante.
    ax.add_patch(Rectangle((X(-20), Y(8)), 40, 4, fc="0.94", ec="0.35", lw=0.5))
    ax.add_patch(Rectangle((X(-10.5), Y(10.2)), 21, 2.2, fc="C2", ec="none"))
    ax.text(X(0), Y(14.2), "GY-302", fontsize=5.6, ha="center", color="0.2")
    ax.add_patch(Rectangle((X(-20), Y(14.8)), 40, 2, fc="C1", ec="none"))
    ax.text(X(0), Y(18.0), "difusor PTFE Ø40", fontsize=5.6, ha="center", color="0.2")
    ax.add_patch(Rectangle((X(-6), Y(6)), 12, 8, fc="none", ec="0.4", lw=0.4, ls=":"))
    ax.text(X(0), Y(3.4), "desecante", fontsize=5.2, ha="center", color="0.25")

    eje(ax, X(-46), Y(-8), X(46), Y(-8))
    eje(ax, X(0), Y(-8), X(0), Y(34))
    cota_v(ax, X(-52), Y(0), Y(26), "26", off=-4)
    cota_v(ax, X(-44), Y(26), Y(32), "6", off=-4)
    cota_h(ax, X(-38), X(38), Y(-5), "Ø76", off=-3.5)
    cota_h(ax, X(-30), X(30), Y(29), "ventana Ø60", off=2.5)
    ax.text(bx, 74, "Sección A-A (1:1)", ha="center", fontsize=7.5, weight="bold")

    # Vista superior.
    ox, oy, R = 170, 118, 1.0
    ax.add_patch(Circle((ox, oy), 38 * R, fill=False, ec="black", lw=0.7))
    ax.add_patch(Circle((ox, oy), 30 * R, fill=False, ec="0.4", lw=0.5))
    ax.add_patch(Circle((ox, oy), 20 * R, fill=False, ec="C1", lw=0.5))
    for a in (45, 135, 225, 315):
        x = 34 * math.cos(math.radians(a))
        y = 34 * math.sin(math.radians(a))
        ax.add_patch(Circle((ox + x * R, oy + y * R), 3.5 * R, fill=False,
                            ec="0.3", lw=0.4))
        ax.add_patch(Circle((ox + x * R, oy + y * R), 1.7 * R, fc="0.3", ec="none"))
    ax.text(ox, oy - 52, "Vista superior (1:1)", ha="center", fontsize=7.5,
            weight="bold")
    cota_h(ax, ox - 38 * R, ox + 38 * R, oy - 46, "Ø76", off=-3.5)
    ax.text(ox + 22, oy + 44, "4 x M3 r=34", fontsize=6, color="0.25")

    # Tabla y notas a la derecha.
    filas = [
        ("Pieza", "Cant.", "Material"),
        ("domo_base", "1", "ASA/PETG"),
        ("domo_aro", "1", "ASA/PETG"),
        ("Ventana", "1", "acrílico UV Ø60x3"),
        ("Difusor", "1", "PTFE Ø40x2"),
        ("Junta tórica", "1", "Ø58 x 2 mm"),
        ("Prensaestopas", "1", "PG7"),
        ("Tornillos", "4", "M3x10 inox (autorroscante)"),
    ]
    tabla(ax, 224, 194, "Materiales del domo", filas,
          ancho=(28, 8, 30), fs=6.0, paso=4.0)

    notas = [
        "1. La ventana apoya en el asiento y se sella",
        "   con la junta tórica.",
        "2. El aro aprieta la ventana; no pegar si se",
        "   quiere poder limpiarla.",
        "3. El difusor de PTFE va sobre el GY-302.",
        "4. Colocar desecante y renovarlo en cada",
        "   mantenimiento.",
        "5. El cable sale por el PG7 con gota de goteo.",
        "6. El domo se fija a la torre con 4 M4.",
    ]
    for i, t in enumerate(notas):
        ax.text(224, 156 - i * 4.2, t, fontsize=6.0, color="0.2")

    fig.savefig(PLANOS_DIR / "plano_domo.pdf", format="pdf")
    plt.close(fig)
    print("escrito plano_domo.pdf")


# ---------------------------------------------------------------------------
# Plano de las cajas IP65
# ---------------------------------------------------------------------------

def plano_cajas() -> None:
    fig, ax = pagina(
        "Conjunto de cajas estancas IP65",
        "Gateway (200 x 120 x 75) y garita (150 x 100 x 70). Cara inferior con "
        "prensaestopas; tapa sin perforar.",
        "1:3",
    )
    E = 3.0

    def caja(x0, y0, largo, alto, prof, titulo, gl, color):
        ax.add_patch(Rectangle((x0, y0), largo / E, alto / E, fc=color,
                               ec="black", lw=0.8))
        ax.add_patch(Rectangle((x0 + 4 / E, y0 + 4 / E), (largo - 8) / E,
                               (alto - 8) / E, fill=False, ec="0.45", lw=0.5))
        ax.text(x0 + largo / E / 2, y0 + alto / E + 5, titulo, ha="center",
                fontsize=8, weight="bold")
        for h in gl:
            x = x0 + h["x"] / E
            ax.add_patch(Circle((x, y0 + 3), h["d"] / 2 / E, fill=False,
                                ec="C3", lw=0.7))
        cota_h(ax, x0, x0 + largo / E, y0 - 7, f"{largo:.0f}", off=-4)
        cota_v(ax, x0 - 7, y0, y0 + alto / E, f"{alto:.0f}", off=-4)
        ax.annotate("", xy=(x0 + largo / E + 3, y0 + alto / E),
                    xytext=(x0 + largo / E + 3, y0),
                    arrowprops=dict(arrowstyle="<->", lw=0.4, color="0.3"))
        ax.text(x0 + largo / E + 5, y0 + alto / E / 2, f"prof {prof:.0f}",
                fontsize=6, rotation=90, va="center", color="0.3")

    caja(24, 126, 200, 120, 75, "Gateway: ESP32 + fuente 5 V",
         GLANDS["gateway"], "0.94")
    caja(24, 26, 150, 100, 70, "Garita: Nano + DHT22 + BMP180",
         GLANDS["garita"], "0.97")

    ax.text(198, 194, "Perforaciones de la cara inferior", fontsize=8.5,
            weight="bold")
    yy = 187
    for nombre, gl in (("Gateway", GLANDS["gateway"]), ("Garita", GLANDS["garita"])):
        ax.text(198, yy, nombre, fontsize=7, weight="bold")
        yy -= 4.2
        for h in gl:
            ax.text(198, yy,
                    f"{h['tipo']:5s} Ø{h['d']:4.1f}  x={h['x']:5.1f}  y={h['y']:5.1f}  {h['uso']}",
                    fontsize=6.0, family="monospace")
            yy -= 4.2
        yy -= 2.5

    notas = [
        "• Cajas IP65 de 200x120x75 y 150x100x70; medir la unidad real antes de perforar.",
        "• Perforar solo la cara inferior; la tapa no se perfora.",
        "• Usar las plantillas 1:1 de hardware/fabricacion/plantillas.",
        "• Todos los cables con gota de goteo antes del prensaestopas.",
        "• El PCB va sobre la bandeja impresa, separado del fondo.",
        "• Desecante dentro de cada caja; renovar en cada visita.",
        "• El gateway lleva la fuente 5 V; el Nano se alimenta por el enlace.",
    ]
    for i, t in enumerate(notas):
        ax.text(24, 100 - i * 4.6, t, fontsize=6.4, color="0.2")

    fig.savefig(PLANOS_DIR / "plano_cajas.pdf", format="pdf")
    plt.close(fig)
    print("escrito plano_cajas.pdf")


def main() -> None:
    PLANOS_DIR.mkdir(parents=True, exist_ok=True)
    plano_garita()
    plano_domo()
    plano_cajas()


if __name__ == "__main__":
    main()
