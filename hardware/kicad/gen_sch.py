#!/usr/bin/env python3
"""
Generador de esquematicos KiCad para la estacion meteorologica.

Produce dos proyectos independientes:
  gateway/  -> caja estanca: ESP32 DevKit 38 pines + alimentacion + enlace UART
  garita/   -> nodo de garita: Arduino Nano + DHT22 + BMP180 + BH1750 (domo)

Los archivos .kicad_sch se generan de forma reproducible. Editar este script
y volver a ejecutarlo es preferible a editar el esquematico a mano, salvo para
ajustes visuales menores.

Uso:
    py -3 gen_sch.py
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent


def U() -> str:
    return str(uuid.uuid4())


FONT = '(effects (font (size 1.27 1.27)))'


# --------------------------------------------------------------------------
# Definicion de simbolos
# --------------------------------------------------------------------------

@dataclass
class Pin:
    num: str
    name: str
    side: str          # L, R, T, B
    kind: str = "passive"


@dataclass
class Sym:
    lib_id: str
    prefix: str
    value: str
    pins: list[Pin]
    w: float
    h: float
    pin_len: float = 2.54
    power: bool = False
    hide_numbers: bool = False
    outline: bool = True

    def pin_pos(self, pin: Pin) -> tuple[float, float]:
        """Posicion del punto de conexion en espacio de simbolo (+Y arriba)."""
        if self.power:
            return (0.0, 0.0)
        idx = self.pins.index(pin)
        if pin.side == "L":
            return (-self.w / 2 - self.pin_len, self._slot_y(idx))
        if pin.side == "R":
            return (self.w / 2 + self.pin_len, self._slot_y(idx))
        if pin.side == "T":
            return (self._slot_x(idx), self.h / 2 + self.pin_len)
        return (self._slot_x(idx), -self.h / 2 - self.pin_len)

    def _count(self, side: str) -> int:
        return sum(1 for p in self.pins if p.side == side)

    def _index(self, idx: int, side: str) -> int:
        same = [i for i, p in enumerate(self.pins) if p.side == side]
        return same.index(idx) if idx in same else 0

    def _slot_y(self, idx: int) -> float:
        side = self.pins[idx].side
        n = self._count(side)
        i = self._index(idx, side)
        pitch = 2.54
        top = (n - 1) * pitch / 2
        return top - i * pitch

    def _slot_x(self, idx: int) -> float:
        side = self.pins[idx].side
        n = self._count(side)
        i = self._index(idx, side)
        pitch = 2.54
        left = -(n - 1) * pitch / 2
        return left + i * pitch


def passive_sym(lib, prefix, value, w=5.08, h=2.54, pin_len=1.27) -> Sym:
    return Sym(lib, prefix, value,
               [Pin("1", "1", "L"), Pin("2", "2", "R")],
               w=w, h=h, pin_len=pin_len)


def conn_sym(lib, n) -> Sym:
    pins = [Pin(str(i), str(i), "R") for i in range(1, n + 1)]
    return Sym(lib, "J", f"Conn_01x{n:02d}", pins,
               w=2.54, h=(n - 1) * 2.54 + 2.54, pin_len=2.54)


def module_sym(lib, value, left, right, w, h) -> Sym:
    """left/right: listas de (numero, nombre)."""
    pins: list[Pin] = []
    for num, name in left:
        pins.append(Pin(str(num), name, "L"))
    for num, name in right:
        pins.append(Pin(str(num), name, "R"))
    return Sym(lib, "U", value, pins, w=w, h=h, pin_len=2.54)


def power_sym(lib, name) -> Sym:
    return Sym(lib, "#PWR", name, [Pin("1", name, "B", "power_in")],
               w=2.54, h=2.54, pin_len=0, power=True, outline=False)


# --- Simbolos concretos ---------------------------------------------------

SYMS: dict[str, Sym] = {}


def reg(s: Sym) -> Sym:
    SYMS[s.lib_id] = s
    return s


R = reg(passive_sym("estacion:R", "R", "R", w=5.08, h=2.54))
C = reg(passive_sym("estacion:C", "C", "C", w=2.54, h=3.81))
CP = reg(passive_sym("estacion:CP", "C", "CP", w=5.08, h=5.08))
D = reg(passive_sym("estacion:D", "D", "D", w=5.08, h=5.08))
DS = reg(passive_sym("estacion:D_Schottky", "D", "D_Schottky", w=5.08, h=5.08))
DT = reg(passive_sym("estacion:D_TVS", "D", "D_TVS", w=5.08, h=5.08))
LED = reg(passive_sym("estacion:LED", "D", "LED", w=5.08, h=5.08))
FUSE = reg(passive_sym("estacion:Fuse", "F", "Fuse", w=7.62, h=3.81))

J3 = reg(conn_sym("estacion:Conn_01x03", 3))
J4 = reg(conn_sym("estacion:Conn_01x04", 4))
J5 = reg(conn_sym("estacion:Conn_01x05", 5))

GND = reg(power_sym("estacion:GND", "GND"))
P5 = reg(power_sym("estacion:+5V", "+5V"))
P33 = reg(power_sym("estacion:+3V3", "+3V3"))


class _FlagSym(Sym):
    def pin_pos(self, pin: Pin) -> tuple[float, float]:
        return (0.0, 0.0)


PWR_FLAG = reg(_FlagSym(
    "estacion:PWR_FLAG", "#FLG", "PWR_FLAG",
    [Pin("1", "pwr", "R", "power_out")],
    w=5.08, h=5.08, pin_len=0, power=True, outline=False))

# Numeracion oficial de la huella Module:Arduino_Nano (pareja de
# MCU_Module:Arduino_Nano_v2.x).  No reordenar: el pad N del PCB es el pin N.
NANO = reg(module_sym(
    "estacion:Arduino_Nano", "Arduino_Nano",
    left=[(1, "D1/TX"), (2, "D0/RX"), (3, "RST"), (4, "GND"), (5, "D2"),
          (6, "D3"), (7, "D4"), (8, "D5"), (9, "D6"), (10, "D7"),
          (11, "D8"), (12, "D9"), (13, "D10"), (14, "D11"), (15, "D12")],
    right=[(16, "D13"), (17, "3V3"), (18, "AREF"), (19, "A0"), (20, "A1"),
           (21, "A2"), (22, "A3"), (23, "A4/SDA"), (24, "A5/SCL"),
           (25, "A6"), (26, "A7"), (27, "5V"), (28, "RST"), (29, "GND"),
           (30, "VIN")],
    w=20.32, h=38.1))

ESP32 = reg(module_sym(
    "estacion:ESP32_DevKit_38", "ESP32_DevKit_38",
    left=[(1, "3V3"), (2, "EN"), (3, "GPIO36"), (4, "GPIO39"), (5, "GPIO34"),
          (6, "GPIO35"), (7, "GPIO32"), (8, "GPIO33"), (9, "GPIO25"),
          (10, "GPIO26"), (11, "GPIO27"), (12, "GPIO14"), (13, "GPIO12"),
          (14, "GND"), (15, "GPIO13"), (16, "GPIO9"), (17, "GPIO10"),
          (18, "GPIO11"), (19, "VIN")],
    # Fila derecha del DevKitC V4 (J3), de arriba a abajo. El pin 38 queda
    # arriba (GND, junto al USB) y el 20 abajo (GPIO6, junto a la flash).
    right=[(38, "GND"), (37, "GPIO23"), (36, "GPIO22"), (35, "GPIO1/TX0"),
           (34, "GPIO3/RX0"), (33, "GPIO21"), (32, "GND"), (31, "GPIO19"),
           (30, "GPIO18"), (29, "GPIO5"), (28, "GPIO17/TX2"), (27, "GPIO16/RX2"),
           (26, "GPIO4"), (25, "GPIO0"), (24, "GPIO2"), (23, "GPIO15"),
           (22, "GPIO8"), (21, "GPIO7"), (20, "GPIO6")],
    w=25.4, h=48.26))


# --------------------------------------------------------------------------
# Emision de simbolos
# --------------------------------------------------------------------------

def sym_definition(s: Sym, qualified: bool = True) -> str:
    name = s.lib_id.split(":", 1)[1]
    full = s.lib_id if qualified else name
    out = []
    out.append(f'    (symbol "{full}"')
    out.append('      (pin_names (offset 0.254))')
    if s.hide_numbers:
        out.append('      (pin_numbers (hide yes))')
    out.append(f'      (exclude_from_sim no) (in_bom yes) (on_board yes)')
    if s.power:
        out[-1] = '      (power) (exclude_from_sim no) (in_bom yes) (on_board yes)'
    out.append(f'      (property "Reference" "{s.prefix}" (at 0 {s.h/2+2.54:.2f} 0) {FONT})')
    out.append(f'      (property "Value" "{s.value}" (at 0 {-s.h/2-2.54:.2f} 0) {FONT})')
    out.append(f'      (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))')
    out.append(f'      (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))')
    out.append(f'      (property "Description" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))')

    # Grafico del cuerpo
    out.append(f'      (symbol "{name}_0_1"')
    if s.outline:
        out.append(f'        (rectangle (start {-s.w/2:.2f} {-s.h/2:.2f}) (end {s.w/2:.2f} {s.h/2:.2f})')
        out.append('          (stroke (width 0.254) (type default)) (fill (type none)))')
    if s.lib_id in ("estacion:C", "estacion:CP"):
        out.append(f'        (polyline (pts (xy {-s.w/2+0.6:.2f} {s.h/2:.2f}) (xy {-s.w/2+0.6:.2f} {-s.h/2:.2f}))')
        out.append('          (stroke (width 0.508) (type default)) (fill (type none)))')
        out.append(f'        (polyline (pts (xy {s.w/2-0.6:.2f} {s.h/2:.2f}) (xy {s.w/2-0.6:.2f} {-s.h/2:.2f}))')
        out.append('          (stroke (width 0.508) (type default)) (fill (type none)))')
    if s.lib_id in ("estacion:D", "estacion:D_Schottky", "estacion:D_TVS", "estacion:LED"):
        out.append(f'        (polyline (pts (xy {-s.w/2:.2f} {s.h/2:.2f}) (xy {s.w/2:.2f} 0) (xy {-s.w/2:.2f} {-s.h/2:.2f}) (xy {-s.w/2:.2f} {s.h/2:.2f}))')
        out.append('          (stroke (width 0.254) (type default)) (fill (type none)))')
        out.append(f'        (polyline (pts (xy {s.w/2:.2f} {s.h/2:.2f}) (xy {s.w/2:.2f} {-s.h/2:.2f}))')
        out.append('          (stroke (width 0.254) (type default)) (fill (type none)))')
    if s.power:
        out.append('        (polyline (pts (xy 0 0) (xy 0 -1.27))')
        out.append('          (stroke (width 0.254) (type default)) (fill (type none)))')
        if s.value == "GND":
            out.append('        (polyline (pts (xy -1.27 -1.27) (xy 1.27 -1.27) (xy 0 -2.54) (xy -1.27 -1.27))')
            out.append('          (stroke (width 0.254) (type default)) (fill (type none)))')
        else:
            out.append('        (polyline (pts (xy -1.27 -1.27) (xy 1.27 -1.27) (xy 1.27 -2.03) (xy 0 -2.54) (xy -1.27 -2.03) (xy -1.27 -1.27))')
            out.append('          (stroke (width 0.254) (type default)) (fill (type none)))')
    out.append('      )')

    # Pines
    out.append(f'      (symbol "{name}_1_1"')
    for pin in s.pins:
        px, py = s.pin_pos(pin)
        if pin.side == "L":
            ang = 0
        elif pin.side == "R":
            ang = 180
        elif pin.side == "T":
            ang = 270
        else:
            ang = 90
        kind = pin.kind
        out.append(f'        (pin {kind} line (at {px:.3f} {py:.3f} {ang}) (length {s.pin_len:.3f})')
        out.append(f'          (name "{pin.name}" (effects (font (size 1.0 1.0))))')
        out.append(f'          (number "{pin.num}" (effects (font (size 1.0 1.0)))))')
    out.append('      )')
    out.append('    )')
    return "\n".join(out)


# --------------------------------------------------------------------------
# Colocacion e interconexion
# --------------------------------------------------------------------------

@dataclass
class Placed:
    ref: str
    sym: Sym
    x: float
    y: float
    value: str
    footprint: str
    nets: dict[str, str] = field(default_factory=dict)   # pin num -> net
    nc: set[str] = field(default_factory=set)

    def pin_xy(self, pin: Pin) -> tuple[float, float]:
        px, py = self.sym.pin_pos(pin)
        return (self.x + px, self.y - py)


class Board:
    def __init__(self, name: str, title: str, paper: str = "A3"):
        self.name = name
        self.title = title
        self.paper = paper
        self.root = U()
        self.parts: list[Placed] = []
        self.wires: list[tuple[float, float, float, float]] = []
        self.labels: list[tuple[str, float, float, int]] = []
        self.ncs: list[tuple[float, float]] = []
        self.power_refs: list[tuple[str, float, float]] = []
        self.extra_syms: list[tuple[str, float, float]] = []
        self._pwr = 0

    def add(self, ref, sym, x, y, value=None, footprint="", nets=None, nc=None) -> Placed:
        x = round(x / 1.27) * 1.27
        y = round(y / 1.27) * 1.27
        p = Placed(ref, sym, x, y, value or sym.value, footprint,
                   nets or {}, set(nc or []))
        self.parts.append(p)
        return p

    def connect(self) -> None:
        for p in self.parts:
            for pin in p.sym.pins:
                x, y = p.pin_xy(pin)
                if pin.num in p.nc:
                    self.ncs.append((x, y))
                    continue
                net = p.nets.get(pin.num)
                if net is None:
                    continue
                # stub hacia afuera segun el lado
                dx, dy = {"L": (-5.08, 0), "R": (5.08, 0),
                          "T": (0, -5.08), "B": (0, 5.08)}[pin.side]
                ex, ey = x + dx, y + dy
                self.wires.append((x, y, ex, ey))
                if net in ("+5V", "+3V3", "GND"):
                    self._pwr += 1
                    sym = {"+5V": P5, "+3V3": P33, "GND": GND}[net]
                    self.power_refs.append((f"#PWR{self._pwr:03d}", ex, ey, sym))
                else:
                    ang = {"L": 180, "R": 0, "T": 90, "B": 270}[pin.side]
                    self.labels.append((net, ex, ey, ang))

    def render(self) -> str:
        self.connect()
        lines = []
        lines.append("(kicad_sch")
        lines.append("\t(version 20250114)")
        lines.append('\t(generator "eeschema")')
        lines.append('\t(generator_version "10.0")')
        lines.append(f'\t(uuid "{self.root}")')
        lines.append(f'\t(paper "{self.paper}")')
        lines.append('\t(title_block')
        lines.append(f'\t\t(title "{self.title}")')
        lines.append('\t\t(rev "1.0")')
        lines.append('\t\t(company "Estacion Meteo")')
        lines.append('\t)')
        lines.append('\t(lib_symbols')
        for s in SYMS.values():
            lines.append(sym_definition(s))
        lines.append('\t)')

        for net, x, y, ang in self.labels:
            just = "left" if ang == 0 else ("right" if ang == 180 else "left")
            lines.append(f'\t(global_label "{net}" (shape passive) (at {x:.3f} {y:.3f} {ang})')
            lines.append(f'\t\t(effects (font (size 1.27 1.27)) (justify {just}))')
            lines.append(f'\t\t(uuid "{U()}"))')

        for x1, y1, x2, y2 in self.wires:
            lines.append(f'\t(wire (pts (xy {x1:.3f} {y1:.3f}) (xy {x2:.3f} {y2:.3f}))')
            lines.append('\t\t(stroke (width 0) (type default))')
            lines.append(f'\t\t(uuid "{U()}"))')

        for x, y in self.ncs:
            lines.append(f'\t(no_connect (at {x:.3f} {y:.3f}) (uuid "{U()}"))')

        for p in self.parts:
            lines.append(self._render_part(p))

        for ref, x, y, sym in self.power_refs:
            lines.append(self._render_part(
                Placed(ref, sym, x, y, sym.value, "", {}, set())))

        lines.append('\t(sheet_instances (path "/" (page "1")))')
        lines.append('\t(embedded_fonts no)')
        lines.append(')')
        return "\n".join(lines) + "\n"

    def _render_part(self, p: Placed) -> str:
        out = []
        out.append('\t(symbol')
        out.append(f'\t\t(lib_id "{p.sym.lib_id}")')
        out.append(f'\t\t(at {p.x:.3f} {p.y:.3f} 0)')
        out.append('\t\t(unit 1)')
        out.append('\t\t(exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no)')
        out.append(f'\t\t(uuid "{U()}")')
        out.append(f'\t\t(property "Reference" "{p.ref}" (at {p.x:.3f} {p.y - p.sym.h/2 - 2.54:.3f} 0) {FONT})')
        out.append(f'\t\t(property "Value" "{p.value}" (at {p.x:.3f} {p.y + p.sym.h/2 + 2.54:.3f} 0) {FONT})')
        out.append(f'\t\t(property "Footprint" "{p.footprint}" (at {p.x:.3f} {p.y:.3f} 0) (effects (font (size 1.27 1.27)) (hide yes)))')
        out.append(f'\t\t(property "Datasheet" "" (at {p.x:.3f} {p.y:.3f} 0) (effects (font (size 1.27 1.27)) (hide yes)))')
        out.append(f'\t\t(property "Description" "" (at {p.x:.3f} {p.y:.3f} 0) (effects (font (size 1.27 1.27)) (hide yes)))')
        for pin in p.sym.pins:
            out.append(f'\t\t(pin "{pin.num}" (uuid "{U()}"))')
        out.append('\t\t(instances')
        out.append(f'\t\t\t(project "{self.name}"')
        out.append(f'\t\t\t\t(path "/{self.root}"')
        out.append(f'\t\t\t\t\t(reference "{p.ref}") (unit 1)')
        out.append('\t\t\t\t)')
        out.append('\t\t\t)')
        out.append('\t\t)')
        out.append('\t)')
        return "\n".join(out)


# --------------------------------------------------------------------------
# Footprints
# --------------------------------------------------------------------------

FP = {
    "R": "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal",
    "C": "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm",
    "CP": "Capacitor_THT:CP_Radial_D8.0mm_P3.50mm",
    "D": "Diode_THT:D_DO-201AD_P15.24mm_Horizontal",
    "D_DO15": "Diode_THT:D_DO-15_P10.16mm_Horizontal",
    "FUSE": "Fuse:Fuseholder_Clip-5x20mm_Littelfuse_111_Lateral_P18.80x5.00mm_D1.17mm_Horizontal",
    "LED": "LED_THT:LED_D5.0mm",
    "J3": "Connector_JST:JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical",
    "J4": "Connector_JST:JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical",
    "J5": "Connector_JST:JST_XH_B5B-XH-A_1x05_P2.50mm_Vertical",
    "TERM2": "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal",
    "HDR3": "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
    "NANO": "Module:Arduino_Nano",
    "ESP32": "estacion:ESP32_DevKit_38pin",
    "MOUNT": "MountingHole:MountingHole_3.2mm_M3",
}


# --------------------------------------------------------------------------
# Placa GATEWAY (caja)
# --------------------------------------------------------------------------

def build_gateway() -> Board:
    b = Board("gateway", "Estacion Meteo - Gateway (caja estanca)")
    g = b
    X = 60

    # Alimentacion
    j1 = g.add("J1", conn_sym("estacion:Conn_01x02", 2), 0, 0, "5V IN", FP["TERM2"],
               nets={"1": "VIN_F", "2": "GND"})
    reg(j1.sym)

    f1 = g.add("F1", FUSE, X, 0, "1A", FP["FUSE"],
               nets={"1": "VIN_F", "2": "+5V"})
    d1 = g.add("D1", DS, X, 40, "1N5822", FP["D"],
               nets={"1": "+5V", "2": "GND"})
    d2 = g.add("D2", DT, X, 70, "SA5.0A", FP["D_DO15"],
               nets={"1": "+5V", "2": "GND"})
    c1 = g.add("C1", CP, X, 100, "1000uF/16V", FP["CP"],
               nets={"1": "+5V", "2": "GND"})
    c2 = g.add("C2", C, X, 130, "100nF", FP["C"],
               nets={"1": "+5V", "2": "GND"})

    # LED de encendido
    r3 = g.add("R3", R, 160, 0, "1k", FP["R"],
               nets={"1": "+5V", "2": "LED_A"})
    d3 = g.add("D3", LED, 160, 30, "Verde", FP["LED"],
               nets={"1": "GND", "2": "LED_A"})

    # Enlace UART
    j2 = g.add("J2", J5, 0, 150, "LINKA", FP["J5"],
               nets={"1": "+5V", "2": "GND", "3": "NANO_TX",
                     "4": "NANO_RX", "5": "GND"})
    r1 = g.add("R1", R, 160, 70, "10k", FP["R"],
               nets={"1": "NANO_TX", "2": "ESP_RX"})
    r2 = g.add("R2", R, 160, 100, "20k", FP["R"],
               nets={"1": "ESP_RX", "2": "GND"})
    r4 = g.add("R4", R, 160, 130, "330R", FP["R"],
               nets={"1": "NANO_RX_ESP", "2": "NANO_RX"})

    # I2C auxiliar
    j3 = g.add("J3", J4, 0, 220, "I2C AUX", FP["J4"],
               nets={"1": "+3V3", "2": "GND", "3": "I2C_SDA", "4": "I2C_SCL"})

    # ESP32
    esp_nets = {
        "1": "+3V3", "14": "GND", "19": "+5V", "32": "GND", "38": "GND",
        "28": "NANO_RX_ESP",   # GPIO17/TX2 -> Nano RX (via R4)
        "27": "ESP_RX",        # GPIO16/RX2 <- Nano TX (via R1/R2)
        "33": "I2C_SDA",       # GPIO21
        "36": "I2C_SCL",       # GPIO22
    }
    esp_nc = {str(n) for n in range(1, 39)} - set(esp_nets)
    u1 = g.add("U1", ESP32, 300, 120, "ESP32 DevKit 38p", FP["ESP32"],
               nets=esp_nets, nc=esp_nc)

    # Banderas de alimentacion para ERC
    for i, net in enumerate(("+5V", "+3V3", "GND"), 1):
        g.add(f"#FLG0{i}", PWR_FLAG, 400, 40 + i * 30, "PWR_FLAG", "",
              nets={"1": net})
    return b


# --------------------------------------------------------------------------
# Placa GARITA
# --------------------------------------------------------------------------

def build_garita() -> Board:
    b = Board("garita", "Estacion Meteo - Nodo de garita (Nano y sensores)")
    g = b

    j1 = g.add("J1", J5, 0, 0, "LINKA", FP["J5"],
               nets={"1": "+5V", "2": "GND", "3": "NANO_TX",
                     "4": "NANO_RX", "5": "GND"})

    j2 = g.add("J2", J3, 0, 100, "DHT22", FP["J3"],
               nets={"1": "+5V", "2": "DHT_DATA", "3": "GND"})
    r1 = g.add("R1", R, 100, 100, "10k", FP["R"],
               nets={"1": "+5V", "2": "DHT_DATA"})

    j3 = g.add("J3", J4, 0, 170, "BMP180", FP["J4"],
               nets={"1": "+5V", "2": "GND", "3": "SDA", "4": "SCL"})

    j4 = g.add("J4", J4, 0, 240, "BH1750 DOMO", FP["J4"],
               nets={"1": "BH_VCC", "2": "GND", "3": "SDA", "4": "SCL"})

    jp1 = g.add("JP1", J3, 130, 240, "VCC BH", FP["HDR3"],
                nets={"1": "+5V", "2": "BH_VCC", "3": "+3V3"})

    r2 = g.add("R2", R, 130, 170, "4k7", FP["R"],
               nets={"1": "+3V3", "2": "SDA"})
    r3 = g.add("R3", R, 130, 200, "4k7", FP["R"],
               nets={"1": "+3V3", "2": "SCL"})

    c1 = g.add("C1", CP, 130, 0, "10uF", FP["CP"],
               nets={"1": "+5V", "2": "GND"})
    c2 = g.add("C2", C, 130, 30, "100nF", FP["C"],
               nets={"1": "+5V", "2": "GND"})

    r4 = g.add("R4", R, 130, 60, "1k", FP["R"],
               nets={"1": "+5V", "2": "LED_A"})
    d1 = g.add("D1", LED, 130, 90, "Verde", FP["LED"],
               nets={"1": "GND", "2": "LED_A"})

    nano_nets = {
        "1": "NANO_TX", "2": "NANO_RX", "4": "GND", "5": "DHT_DATA",
        "17": "+3V3", "23": "SDA", "24": "SCL", "27": "+5V", "29": "GND",
    }
    nano_nc = {str(n) for n in range(1, 31)} - set(nano_nets)
    u1 = g.add("U1", NANO, 300, 140, "Arduino Nano", FP["NANO"],
               nets=nano_nets, nc=nano_nc)

    for i, net in enumerate(("+5V", "+3V3", "GND"), 1):
        g.add(f"#FLG0{i}", PWR_FLAG, 400, 40 + i * 30, "PWR_FLAG", "",
              nets={"1": net})
    return b


# --------------------------------------------------------------------------

def write_project(b: Board, folder: str) -> None:
    d = HERE / folder
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{folder}.kicad_sch").write_text(b.render(), encoding="utf-8")
    pro = {
        "meta": {"filename": f"{folder}.kicad_pro", "version": 1},
        "sheets": [[b.root, "Root"]],
        "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []},
    }
    import json
    (d / f"{folder}.kicad_pro").write_text(json.dumps(pro, indent=2), encoding="utf-8")
    print(f"escrito {d/folder}.kicad_sch")


def write_libraries() -> None:
    """Biblioteca de simbolos propia + tablas de biblioteca por proyecto."""
    lines = [
        '(kicad_symbol_lib',
        '\t(version 20241209)',
        '\t(generator "kicad_symbol_editor")',
        '\t(generator_version "10.0")',
    ]
    for s in SYMS.values():
        lines.append(sym_definition(s, qualified=False))
    lines.append(')')
    (HERE / "estacion.kicad_sym").write_text("\n".join(lines) + "\n", encoding="utf-8")

    sym_table = (
        '(sym_lib_table\n'
        '\t(version 7)\n'
        '\t(lib (name "estacion") (type "KiCad")\n'
        '\t\t(uri "${KIPRJMOD}/../estacion.kicad_sym")\n'
        '\t\t(options "") (descr "Simbolos propios de la estacion"))\n'
        ')\n'
    )
    fp_table = (
        '(fp_lib_table\n'
        '\t(version 7)\n'
        '\t(lib (name "estacion") (type "KiCad")\n'
        '\t\t(uri "${KIPRJMOD}/../estacion.pretty")\n'
        '\t\t(options "") (descr "Huellas propias de la estacion"))\n'
        ')\n'
    )
    for folder in ("gateway", "garita"):
        d = HERE / folder
        d.mkdir(parents=True, exist_ok=True)
        (d / "sym-lib-table").write_text(sym_table, encoding="utf-8")
        (d / "fp-lib-table").write_text(fp_table, encoding="utf-8")


def main() -> None:
    gw = build_gateway()
    gt = build_garita()
    write_libraries()
    write_project(gw, "gateway")
    write_project(gt, "garita")


if __name__ == "__main__":
    main()
