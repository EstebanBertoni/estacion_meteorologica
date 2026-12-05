#!/usr/bin/env python3
"""
Genera la huella del ESP32 DevKit de 38 pines (2x19, paso 2.54 mm).

La separacion entre filas depende del clon:
  - DevKitC / NodeMCU-32S: 22.86 mm (0.9")  <- por defecto (confirmado)
  - Clones anchos: 25.4 mm (1.0")

Si la placa real midiera 25.4 mm, cambiar ROW_SPACING y regenerar.
Antes de fabricar, imprimir la plantilla 1:1 y apoyar la placa encima.

Uso:
    py -3 gen_fp.py
"""

from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "estacion.pretty" / "ESP32_DevKit_38pin.kicad_mod"

ROW_SPACING = 22.86     # 22.86 = 0.9" (DevKitC)  |  25.4 = 1.0"
PITCH = 2.54
NPINS_SIDE = 19
PAD = 1.7
DRILL = 1.0

Y0 = -(NPINS_SIDE - 1) * PITCH / 2.0     # -22.86
HALF_X = ROW_SPACING / 2.0
HALF_Y = (NPINS_SIDE - 1) * PITCH / 2.0 + PITCH
BODY_HX = 13.97
BODY_HY = 24.13


def f(v: float) -> str:
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return s if s not in ("-0", "") else "0"


def main() -> None:
    lines = []
    a = lines.append
    a('(footprint "ESP32_DevKit_38pin"')
    a('\t(version 20240108)')
    a('\t(generator "pcbnew")')
    a(f'\t(descr "ESP32 DevKit 38 pines, 2x19, paso 2.54 mm, filas a {f(ROW_SPACING)} mm")')
    a('\t(tags "ESP32 DevKit 38pin WROOM devkitc nodemcu")')
    a('\t(attr through_hole)')
    a('\t(fp_text reference "REF**" (at 0 -27) (layer "F.SilkS")')
    a('\t\t(effects (font (size 1 1) (thickness 0.15))))')
    a('\t(fp_text value "ESP32_DevKit_38pin" (at 0 27) (layer "F.Fab")')
    a('\t\t(effects (font (size 1 1) (thickness 0.15))))')

    # Contorno de silk y courtyard
    def rect(hx, hy, layer, width=0.12):
        pts = [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy), (-hx, -hy)]
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            a(f'\t(fp_line (start {f(x1)} {f(y1)}) (end {f(x2)} {f(y2)})')
            a(f'\t\t(stroke (width {width}) (type solid)) (layer "{layer}"))')

    rect(BODY_HX + 0.5, BODY_HY + 0.5, "F.SilkS")
    rect(BODY_HX + 1.2, BODY_HY + 1.2, "F.CrtYd", 0.05)
    rect(BODY_HX, BODY_HY, "F.Fab", 0.1)

    # Marca de pin 1 (esquina superior izquierda) y USB (borde inferior)
    a(f'\t(fp_line (start {f(-BODY_HX)} {f(-BODY_HY)} ) (end {f(-BODY_HX + 3)} {f(-BODY_HY)})')
    a('\t\t(stroke (width 0.3) (type solid)) (layer "F.SilkS"))')
    a(f'\t(fp_line (start {f(-BODY_HX)} {f(-BODY_HY)}) (end {f(-BODY_HX)} {f(-BODY_HY + 3)})')
    a('\t\t(stroke (width 0.3) (type solid)) (layer "F.SilkS"))')
    a('\t(fp_text user "USB" (at 0 26.5) (layer "F.SilkS")')
    a('\t\t(effects (font (size 0.8 0.8) (thickness 0.12))))')

    # Pads: izquierda 1..19 de arriba a abajo, derecha 20..38 de abajo a arriba
    for i in range(NPINS_SIDE):
        num = i + 1
        x = -HALF_X
        y = Y0 + i * PITCH
        shape = "rect" if num == 1 else "oval"
        a(f'\t(pad "{num}" thru_hole {shape} (at {f(x)} {f(y)}) (size {f(PAD)} {f(PAD)}) (drill {f(DRILL)})')
        a('\t\t(layers "*.Cu" "*.Mask"))')
    for i in range(NPINS_SIDE):
        num = 20 + i
        x = HALF_X
        y = HALF_Y - PITCH - i * PITCH     # pin 20 abajo, pin 38 arriba
        a(f'\t(pad "{num}" thru_hole oval (at {f(x)} {f(y)}) (size {f(PAD)} {f(PAD)}) (drill {f(DRILL)})')
        a('\t\t(layers "*.Cu" "*.Mask"))')

    a(')')
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"escrito {OUT}")


if __name__ == "__main__":
    main()
