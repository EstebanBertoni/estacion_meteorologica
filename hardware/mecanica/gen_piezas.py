#!/usr/bin/env python3
"""Genera las piezas imprimibles (STL) de cajas, garita y domo."""

from __future__ import annotations

import math

from mecanica_lib import (
    P,
    box_xyz,
    cyl,
    cyl_x,
    diff,
    guardar_parametros,
    guardar_stl,
    rbox,
    rod_holes,
    slot_radial,
    tube,
    uni,
)


def bandeja(nombre: str, cfg: dict, pcb: dict) -> None:
    """Bandeja con separadores para atornillar el PCB y patas para apoyar."""
    w, h, t = cfg["w"], cfg["h"], cfg["t"]
    pie, sep = cfg["pie"], cfg["separador"]
    # El PCB queda centrado en la bandeja.
    ox = (w - pcb["w"]) / 2.0
    oy = (h - pcb["h"]) / 2.0

    base = rbox(w, h, t, r=6, x=w / 2.0, y=h / 2.0, z=0)
    patas = [
        cyl(7, pie, x, y, -pie, sec=32)
        for x, y in ((15, 15), (w - 15, 15), (15, h - 15), (w - 15, h - 15))
    ]
    refuerzos = [
        box_xyz(10, h / 2 - 20, -pie, w - 10, h / 2 - 17, 0),
        box_xyz(10, h / 2 + 17, -pie, w - 10, h / 2 + 20, 0),
    ]
    separadores = []
    for px, py in pcb["holes"]:
        x, y = px + ox, py + oy
        separadores.append(cyl(3.5, sep, x, y, t, sec=32))

    m = uni(base, *patas, *refuerzos, *separadores)

    # Alojamiento para inserts roscados M3 (4 mm de diámetro, 6 mm de profundidad).
    inserts = [
        cyl(2.0, 6.2, px + ox, py + oy, t + sep - 6.0, sec=32)
        for px, py in pcb["holes"]
    ]
    # Muesca para levantar la bandeja y alivios de cables.
    muesca = cyl(8, t + 2, 0, h / 2, -1, sec=32)
    alivios = [
        box_xyz(w - 22, h / 2 - 6, -1, w + 1, h / 2 + 6, t + 1),
        box_xyz(ox + pcb["w"] / 2 - 8, 0, -1, ox + pcb["w"] / 2 + 8, 8, t + 1),
    ]
    m = diff(m, *inserts, muesca, *alivios)
    guardar_stl(nombre, m)


def placa_garita() -> None:
    g = P["garita"]
    ro = g["plato_d"] / 2.0
    t = g["plato_t"]
    rh = g["plato_hueco_d"] / 2.0
    labio_h = g["plato_labio_h"]
    collar_h = g["plato_collar_h"]

    plato = cyl(ro, t, z=0)
    labio = tube(ro, ro - 3.0, labio_h, z=-labio_h)
    collar = tube(rh + 4.0, rh, collar_h, z=t)
    m = uni(plato, labio, collar)
    m = diff(m, *rod_holes(-1, t + 1))
    guardar_stl("garita_plato", m)


def tapa_garita() -> None:
    g = P["garita"]
    ro = g["tapa_d"] / 2.0
    t = g["tapa_t"]
    cap = cyl(ro, t, z=0)
    labio = tube(ro, ro - 3.0, g["tapa_labio_h"], z=-g["tapa_labio_h"])
    m = uni(cap, labio)
    m = diff(m, *rod_holes(-1, t + 1))
    # Agujeros para la torre del domo (patrón 40 x 40 mm).
    torre = [
        cyl(P["torre"]["tornillo"] / 2.0, t + 0.4, x, y, -0.2, sec=32)
        for x in (-20, 20)
        for y in (-20, 20)
    ]
    m = diff(m, *torre)
    guardar_stl("garita_tapa", m)


def base_garita() -> None:
    g = P["garita"]
    ro = g["plato_d"] / 2.0
    t = g["plato_t"]
    rh = g["plato_hueco_d"] / 2.0
    # La base queda por debajo del nivel 0 para que la brida de la cámara
    # apoye en su cara superior y la pila de platos empiece en z=0.
    cap = cyl(ro, t, z=-t)
    m = diff(
        cap,
        cyl(rh, t + 0.4, z=-t - 0.2, sec=64),
        *rod_holes(-t - 1, 1),
        # 4 agujeros M4 para la placa adaptadora de mástil (100 x 40 mm).
        *[
            cyl(2.25, t + 0.4, x, y, -t - 0.2, sec=32)
            for x in (-50, 50)
            for y in (-20, 20)
        ],
    )
    guardar_stl("garita_base", m)


def separadores_garita() -> None:
    g = P["garita"]
    for nombre, alto in (("garita_separador_12", g["paso"]),
                         ("garita_separador_9", g["separador_9"])):
        m = tube(4.0, g["varilla_d"] / 2.0 + 0.1, alto, sec=32)
        guardar_stl(nombre, m)


def camara_garita() -> None:
    g = P["garita"]
    ro = g["camara_od"] / 2.0
    ri = g["camara_id"] / 2.0
    z0 = g["camara_base_z"]
    h = g["camara_h"]
    brida = cyl(g["brida_d"] / 2.0, 3.0, z=z0 - 3.0)
    tubo = tube(ro, ri, h, z=z0)
    m = uni(brida, tubo)

    # Ranuras de ventilación en dos alturas para que el aire cruce la cámara.
    ranuras = []
    for i in range(6):
        ranuras.append(slot_radial(i * 60.0, ro, width=6.0, depth=8.0, z0=20, z1=44))
        ranuras.append(slot_radial(i * 60.0 + 30.0, ro, width=6.0, depth=8.0, z0=48, z1=72))
    # Alojamiento para la malla antinsectos en la brida inferior.
    malla = tube(29.0, 22.0, 1.2, z=z0 - 3.2, sec=64)
    m = diff(m, *ranuras, malla)
    guardar_stl("garita_camara", m)


def soporte_sensor(nombre: str, slot_w: float, slot_d: float,
                   agujeros: int = 8) -> None:
    r = P["garita"]["camara_id"] / 2.0 - 0.4
    t = 2.0
    disco = cyl(r, t, z=0)
    slot = box_xyz(-slot_w / 2, -slot_d / 2, -0.2, slot_w / 2, slot_d / 2, t + 0.2)
    alivio = box_xyz(-r - 1, -3.0, -0.2, 0, 3.0, t + 0.2)
    ventilacion = []
    for i in range(agujeros):
        a = 2 * math.pi * i / agujeros
        ventilacion.append(cyl(2.4, t + 0.4, (r - 5) * math.cos(a),
                               (r - 5) * math.sin(a), -0.2, sec=24))
    m = diff(disco, slot, alivio, *ventilacion)
    guardar_stl(nombre, m)


def placa_adaptador_mastil() -> None:
    # Interfaz universal entre la base de la garita y una abrazadera comercial.
    m = rbox(140, 90, 6, r=6, z=0)
    m = diff(
        m,
        cyl(25, 8, z=-1, sec=64),  # paso de aire al centro
        *[cyl(2.25, 8, x, y, -1, sec=32) for x in (-50, 50) for y in (-20, 20)],
        *[box_xyz(x - 4, y - 10, -1, x + 4, y + 10, 7) for x in (-55, 55) for y in (-30, 30)],
    )
    guardar_stl("placa_adaptador_mastil", m)


def torre_domo() -> None:
    t = P["torre"]
    lado, pared, alto = t["tubo"], t["pared"], t["alto"]
    placa, pt, paso = t["placa"], t["placa_t"], t["paso_tornillo"]
    tornillo = t["tornillo"]

    # Base: placa con 4 agujeros y un cubo de alineación para el tubo.
    base = rbox(placa, placa, pt, r=5, z=0)
    base = diff(
        base,
        *[cyl(tornillo / 2, pt + 0.4, x, y, -0.2, sec=32)
          for x in (-paso / 2, paso / 2) for y in (-paso / 2, paso / 2)],
    )
    guardar_stl("torre_base", base)

    # Tubo hueco de 20 x 20 mm.
    tubo = diff(
        box_xyz(-lado / 2, -lado / 2, 0, lado / 2, lado / 2, alto),
        box_xyz(-lado / 2 + pared, -lado / 2 + pared, -0.1,
                lado / 2 - pared, lado / 2 - pared, alto + 0.1),
    )
    guardar_stl("torre_tubo", tubo)

    # Tapa: placa con 4 agujeros y cubo de alineación; el tubo se pega encima.
    tapa = rbox(placa, placa, pt, r=5, z=0)
    tapa = diff(
        tapa,
        *[cyl(tornillo / 2, pt + 0.4, x, y, -0.2, sec=32)
          for x in (-paso / 2, paso / 2) for y in (-paso / 2, paso / 2)],
    )
    guardar_stl("torre_tapa", tapa)


def domo_base() -> None:
    d = P["domo"]
    ro = d["base_d"] / 2.0
    h = d["base_h"]
    pared = d["pared"]
    ri = ro - pared

    base = cyl(ro, h, z=0)
    # Vaciar el interior dejando una pared de 5 mm y un piso de 6 mm.
    base = diff(base, cyl(ri, h - 5.8, z=6.2, sec=64))

    # Asiento de la ventana (reborde interior) y ranura para la junta tórica.
    asiento = tube(ri, 28.0, 3.0, z=20.0, sec=64)
    base = uni(base, asiento)
    base = diff(base, tube(30.5, 28.5, 1.8, z=21.4, sec=64))

    # Torres de los tornillos M3 del aro.
    for a in (45, 135, 225, 315):
        x = 34.0 * math.cos(math.radians(a))
        y = 34.0 * math.sin(math.radians(a))
        base = uni(base, cyl(3.5, 20.0, x, y, 6.0, sec=32))

    # Plataforma del GY-302, con alojamiento y paso de cable.
    plataforma = cyl(20.0, 4.0, z=8.0, sec=64)
    for a in (90, 210, 330):
        x = 16.0 * math.cos(math.radians(a))
        y = 16.0 * math.sin(math.radians(a))
        plataforma = uni(plataforma, cyl(2.0, 2.0, x, y, 6.0, sec=24))
    base = uni(base, plataforma)
    base = diff(
        base,
        box_xyz(-10.5, -8.0, 10.2, 10.5, 8.0, 12.4),  # bolsillo GY-302
        box_xyz(14.0, -3.0, 7.8, 21.0, 3.0, 12.4),     # muesca de cable
    )

    # Postes para apoyar el difusor de PTFE (40 mm) sobre el sensor.
    for a in (90, 210, 330):
        x = 17.0 * math.cos(math.radians(a))
        y = 17.0 * math.sin(math.radians(a))
        base = uni(base, cyl(1.5, 2.5, x, y, 12.0, sec=24))

    # Compartimento de desecante (12 x 12 mm) con ranuras.
    des = box_xyz(-6, 20, 6, 6, 32, 14)
    des = diff(
        des,
        box_xyz(-4.5, 21.5, 7.5, 4.5, 30.5, 14.5),
        *[box_xyz(-0.8, 20.5, 9 + i * 2, 0.8, 21.8, 10 + i * 2) for i in range(3)],
    )
    base = uni(base, des)

    # Prensaestopas PG7 en el lateral (eje X).
    pad = box_xyz(ro - 1, -9, 9, ro + 6, 9, 21)
    base = uni(base, pad)
    base = diff(base, cyl_x(6.25, 24, ro + 1, 0, 15, sec=32))

    # Tornillos del aro: pilotos M3 en las torres.
    for a in (45, 135, 225, 315):
        x = 34.0 * math.cos(math.radians(a))
        y = 34.0 * math.sin(math.radians(a))
        base = diff(base, cyl(1.35, 6.4, x, y, 20.0, sec=24))

    # Fijación del domo a la torre: 4 tornillos M4 desde el interior del domo
    # hacia abajo, con tuerca accesible bajo la tapa de la torre. El piso del
    # domo lleva avellanado para que la cabeza no estorbe al GY-302.
    for x in (-20, 20):
        for y in (-20, 20):
            base = diff(base, cyl(2.25, 6.4, x, y, -0.2, sec=24))
            base = diff(base, cyl(4.0, 3.2, x, y, 2.8, sec=24))

    guardar_stl("domo_base", base)


def domo_aro() -> None:
    d = P["domo"]
    ro = d["base_d"] / 2.0
    # Aro de apriete liso: la estanqueidad la da la junta tórica del asiento.
    aro = tube(ro, 28.0, d["aro_h"], z=0, sec=64)
    for a in (45, 135, 225, 315):
        x = 34.0 * math.cos(math.radians(a))
        y = 34.0 * math.sin(math.radians(a))
        aro = diff(
            aro,
            cyl(d["tornillo_aro"] / 2.0, d["aro_h"] + 0.4, x, y, -0.2, sec=24),
        )
        aro = diff(aro, cyl(2.5, 3.2, x, y, d["aro_h"] - 3.0, sec=24))
    guardar_stl("domo_aro", aro)


def main() -> None:
    guardar_parametros()
    print("Bandejas")
    bandeja("bandeja_gateway", P["bandeja_gateway"], P["pcb_gateway"])
    bandeja("bandeja_garita", P["bandeja_garita"], P["pcb_garita"])
    print("Garita")
    placa_garita()
    tapa_garita()
    base_garita()
    separadores_garita()
    camara_garita()
    soporte_sensor("soporte_dht22", slot_w=29.0, slot_d=13.0)
    soporte_sensor("soporte_bmp180", slot_w=17.0, slot_d=15.0)
    placa_adaptador_mastil()
    print("Domo")
    torre_domo()
    domo_base()
    domo_aro()


if __name__ == "__main__":
    main()
