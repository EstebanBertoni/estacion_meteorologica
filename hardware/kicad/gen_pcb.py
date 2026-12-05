#!/usr/bin/env python3
"""
Genera las placas KiCad (.kicad_pcb) de la estacion meteorologica.

Estrategia:
  - 2 capas, solo through-hole, sin SMD.
  - Plano de masa en ambas caras (GND no se rutea).
  - El resto de las nets se rutean con A* sobre una grilla de 0.5 mm,
    permitiendo cambios de capa con vias.
  - Las pistas son de 0.3 mm; clearance de diseno 0.25 mm.

Uso:
    py -3 gen_pcb.py            # genera gateway y garita
    py -3 gen_pcb.py --dump     # solo imprime posiciones de pads
"""

from __future__ import annotations

import heapq
import math
import sys
from pathlib import Path

import pcbnew

import gen_sch

HERE = Path(__file__).resolve().parent
KICAD_FP = Path(r"C:\Program Files\KiCad\10.0\share\kicad\footprints")

GRID = 0.5          # mm
TRACK_W = 0.3       # mm
CLEAR = 0.25        # mm
VIA_D = 0.8
VIA_DRILL = 0.4
EDGE_KEEP = 1.0     # mm de margen al borde


def mm(v: float) -> int:
    return pcbnew.FromMM(v)


def vec(x: float, y: float) -> pcbnew.VECTOR2I:
    return pcbnew.VECTOR2I(mm(x), mm(y))


def load_fp(fpid: str):
    lib, name = fpid.split(":", 1)
    base = HERE if lib == "estacion" else KICAD_FP
    fp = pcbnew.FootprintLoad(str(base / f"{lib}.pretty"), name)
    if fp is None:
        raise RuntimeError(f"No se pudo cargar la huella {fpid}")
    return fp


class PCB:
    def __init__(self, title: str, w: float, h: float, filename: Path):
        self.board = pcbnew.BOARD()
        self.board.SetFileName(str(filename))
        self.w, self.h = w, h
        self.nx = int(w / GRID) + 1
        self.ny = int(h / GRID) + 1
        self.fps: dict[str, pcbnew.FOOTPRINT] = {}
        self.nets: dict[str, pcbnew.NETINFO_ITEM] = {}
        self.placements: dict[str, dict[str, str]] = {}
        self.tracks: list[tuple[int, float, float, float, float, str]] = []
        self.vias: list[tuple[float, float, str]] = []
        self.via_points: set[tuple[float, float]] = set()
        self.pad_obstacles: list[tuple[float, float, float, float, str, float]] = []
        self._outline()
        self.board.SetCopperLayerCount(2)

    # -- infraestructura ---------------------------------------------------
    def _outline(self) -> None:
        pts = [(0, 0), (self.w, 0), (self.w, self.h), (0, self.h), (0, 0)]
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            s = pcbnew.PCB_SHAPE(self.board)
            s.SetShape(pcbnew.SHAPE_T_SEGMENT)
            s.SetStart(vec(x1, y1))
            s.SetEnd(vec(x2, y2))
            s.SetLayer(pcbnew.Edge_Cuts)
            s.SetWidth(mm(0.1))
            self.board.Add(s)

    def net(self, name: str) -> pcbnew.NETINFO_ITEM:
        if name not in self.nets:
            n = pcbnew.NETINFO_ITEM(self.board, name)
            self.board.Add(n)
            self.nets[name] = n
        return self.nets[name]

    def place(self, ref: str, fpid: str, x: float, y: float,
              rot: float = 0.0, nets: dict[str, str] | None = None) -> None:
        fp = load_fp(fpid)
        fp.SetReference(ref)
        fp.SetPosition(vec(x, y))
        fp.SetOrientationDegrees(rot)
        nets = nets or {}
        self.placements[ref] = dict(nets)
        for pad in fp.Pads():
            num = pad.GetNumber()
            if num in nets:
                pad.SetNet(self.net(nets[num]))
        self.board.Add(fp)
        self.fps[ref] = fp

    def pad(self, ref: str, num: str):
        return self.fps[ref].FindPadByNumber(num)

    def mount(self, ref: str, x: float, y: float) -> None:
        fp = load_fp("MountingHole:MountingHole_3.2mm_M3")
        fp.SetReference(ref)
        fp.SetPosition(vec(x, y))
        self.board.Add(fp)
        self.fps[ref] = fp

    def check_against(self, sch: gen_sch.Board) -> None:
        """Falla si las nets del PCB no coinciden con el esquemático.

        Las posiciones se definen en este archivo, pero la conectividad es
        responsabilidad de gen_sch.py. Esta comprobación evita que ambas
        fuentes se desincronicen (por ejemplo, al cambiar la polaridad de un
        diodo en el esquemático y olvidarlo en el layout).
        """
        expected = {p.ref: dict(p.nets) for p in sch.parts
                    if not p.ref.startswith("#")}
        errs: list[str] = []
        for ref, nets in sorted(self.placements.items()):
            if ref not in expected:
                errs.append(f"{ref}: no está en el esquemático")
            elif expected[ref] != nets:
                errs.append(f"{ref}: esquemático {expected[ref]} != PCB {nets}")
        for ref in sorted(expected):
            if ref not in self.placements:
                errs.append(f"{ref}: falta en el PCB")
        if errs:
            raise SystemExit(
                "Nets del PCB no coinciden con el esquemático:\n  "
                + "\n  ".join(errs))

    def zone(self, net: str, layer) -> None:
        z = pcbnew.ZONE(self.board)
        z.SetLayer(layer)
        z.SetNet(self.net(net))
        z.SetLocalClearance(mm(CLEAR))
        z.SetMinThickness(mm(0.25))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        o = z.Outline()
        o.NewOutline()
        for x, y in [(0.5, 0.5), (self.w - 0.5, 0.5),
                     (self.w - 0.5, self.h - 0.5), (0.5, self.h - 0.5)]:
            o.Append(mm(x), mm(y))
        self.board.Add(z)

    # -- recoleccion de pads ----------------------------------------------
    def collect(self) -> dict[str, list[pcbnew.PAD]]:
        by_net: dict[str, list[pcbnew.PAD]] = {}
        for fp in self.board.GetFootprints():
            for pad in fp.Pads():
                name = pad.GetNetname()
                if name:
                    by_net.setdefault(name, []).append(pad)
        return by_net

    # -- marcado de obstaculos --------------------------------------------
    def _cell(self, x: float, y: float) -> tuple[int, int]:
        return int(round(x / GRID)), int(round(y / GRID))

    def _mark_circle(self, blocked, layer: int, x: float, y: float, r: float) -> None:
        nx, ny = self.nx, self.ny
        ix0 = max(0, int((x - r) / GRID))
        ix1 = min(nx - 1, int((x + r) / GRID) + 1)
        iy0 = max(0, int((y - r) / GRID))
        iy1 = min(ny - 1, int((y + r) / GRID) + 1)
        r2 = r * r
        arr = blocked[layer]
        for iy in range(iy0, iy1 + 1):
            cy = iy * GRID
            base = iy * nx
            for ix in range(ix0, ix1 + 1):
                cx = ix * GRID
                if (cx - x) ** 2 + (cy - y) ** 2 <= r2:
                    arr[base + ix] = 1

    def _mark_segment(self, blocked, layer: int, x1: float, y1: float,
                      x2: float, y2: float, r: float) -> None:
        nx, ny = self.nx, self.ny
        ix0 = max(0, int((min(x1, x2) - r) / GRID))
        ix1 = min(nx - 1, int((max(x1, x2) + r) / GRID) + 1)
        iy0 = max(0, int((min(y1, y2) - r) / GRID))
        iy1 = min(ny - 1, int((max(y1, y2) + r) / GRID) + 1)
        dx, dy = x2 - x1, y2 - y1
        L2 = dx * dx + dy * dy
        arr = blocked[layer]
        for iy in range(iy0, iy1 + 1):
            cy = iy * GRID
            base = iy * nx
            for ix in range(ix0, ix1 + 1):
                cx = ix * GRID
                if L2 <= 1e-9:
                    t = 0.0
                else:
                    t = ((cx - x1) * dx + (cy - y1) * dy) / L2
                    t = max(0.0, min(1.0, t))
                px, py = x1 + t * dx, y1 + t * dy
                if (cx - px) ** 2 + (cy - py) ** 2 <= r * r:
                    arr[base + ix] = 1

    def _build_blocked(self, netname: str):
        """Devuelve dos mapas: uno para pistas y otro mas estricto para vias.

        Los radios incluyen media diagonal del pad (cubre esquinas) y medio
        paso de grilla (un segmento llega hasta media celda mas alla de su
        centro).  Las vias necesitan ademas su propio radio de cobre.
        """
        N = self.nx * self.ny
        blocked = [bytearray(N), bytearray(N)]
        vblocked = [bytearray(N), bytearray(N)]
        # borde
        em = EDGE_KEEP
        for layer in (0, 1):
            for iy in range(self.ny):
                y = iy * GRID
                for ix in range(self.nx):
                    x = ix * GRID
                    if x < em or y < em or x > self.w - em or y > self.h - em:
                        blocked[layer][iy * self.nx + ix] = 1
                        vblocked[layer][iy * self.nx + ix] = 1
        # pads: para pistas se ignoran los de la misma net; para vias no,
        # porque una via junto a un pad (aunque sea de la misma net) deja
        # los taladros demasiado cerca.
        for x, y, a, b, name, drill in self.pad_obstacles:
            r = math.hypot(a, b)
            if name != netname:
                for layer in (0, 1):
                    self._mark_circle(blocked, layer, x, y,
                                      r + CLEAR + TRACK_W / 2 + GRID / 2 + 0.05)
            for layer in (0, 1):
                self._mark_circle(vblocked, layer, x, y,
                                  r + CLEAR + VIA_D / 2 + 0.05)
        # pistas de otras nets
        for layer, x1, y1, x2, y2, owner in self.tracks:
            if owner == netname:
                continue
            self._mark_segment(blocked, layer, x1, y1, x2, y2,
                               TRACK_W / 2 + CLEAR + TRACK_W / 2 + GRID / 2 + 0.05)
            self._mark_segment(vblocked, layer, x1, y1, x2, y2,
                               TRACK_W / 2 + CLEAR + VIA_D / 2 + GRID / 2 + 0.05)
        # vias de otras nets
        for x, y, owner in self.vias:
            if owner == netname:
                continue
            for layer in (0, 1):
                self._mark_circle(blocked, layer, x, y,
                                  VIA_D / 2 + CLEAR + TRACK_W / 2 + GRID / 2 + 0.05)
                self._mark_circle(vblocked, layer, x, y,
                                  VIA_D / 2 + CLEAR + VIA_D / 2 + 0.05)
        return blocked, vblocked

    # -- A* ----------------------------------------------------------------
    def _astar(self, blocked, vblocked, start, goal):
        nx, ny = self.nx, self.ny
        N = nx * ny
        INF = 1 << 30
        g = [INF] * (2 * N)
        prev = [-1] * (2 * N)

        def idx(l, ix, iy):
            return l * N + iy * nx + ix

        s = idx(*start)
        t = idx(*goal)
        g[s] = 0
        h = abs(start[1] - goal[1]) + abs(start[2] - goal[2])
        heap = [(h, 0, s)]
        dirs = ((1, 0), (-1, 0), (0, 1), (0, -1))

        while heap:
            f, cost, cur = heapq.heappop(heap)
            if cost != g[cur]:
                continue
            if cur == t:
                break
            l = cur // N
            rem = cur - l * N
            iy, ix = divmod(rem, nx)
            # vecinos en la misma capa
            for dx, dy in dirs:
                jx, jy = ix + dx, iy + dy
                if jx < 0 or jy < 0 or jx >= nx or jy >= ny:
                    continue
                if blocked[l][jy * nx + jx]:
                    continue
                nxt = idx(l, jx, jy)
                nc = cost + 1
                if nc < g[nxt]:
                    g[nxt] = nc
                    prev[nxt] = cur
                    hh = abs(jx - goal[1]) + abs(jy - goal[2])
                    heapq.heappush(heap, (nc + hh, nc, nxt))
            # cambio de capa: la via ocupa ambas caras
            ol = 1 - l
            cell = iy * nx + ix
            if not vblocked[0][cell] and not vblocked[1][cell]:
                nxt = idx(ol, ix, iy)
                nc = cost + 8
                if nc < g[nxt]:
                    g[nxt] = nc
                    prev[nxt] = cur
                    hh = abs(ix - goal[1]) + abs(iy - goal[2])
                    heapq.heappush(heap, (nc + hh, nc, nxt))

        if g[t] >= INF:
            return None
        path = []
        cur = t
        while cur != -1:
            l = cur // N
            rem = cur - l * N
            iy, ix = divmod(rem, nx)
            path.append((l, ix, iy))
            if cur == s:
                break
            cur = prev[cur]
        path.reverse()
        return path

    # -- ruteo -------------------------------------------------------------
    def _snap(self, x: float, y: float):
        return int(round(x / GRID)), int(round(y / GRID))

    def route_net(self, netname: str, pads: list[pcbnew.PAD]) -> None:
        if len(pads) < 2:
            return
        # ordenar por posicion para rutas cortas y estables
        items = []
        for p in pads:
            pos = p.GetPosition()
            items.append((pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y)))
        items.sort()
        base = items[0]
        blocked, vblocked = self._build_blocked(netname)
        net = self.net(netname)

        # unir cada pad con el primero (estrella)
        for target in items[1:]:
            start = self._snap(*base)
            goal = self._snap(*target)
            # liberar las celdas de los pads de esta net
            for (px, py) in (base, target):
                gx, gy = self._snap(px, py)
                for layer in (0, 1):
                    blocked[layer][gy * self.nx + gx] = 0
                    vblocked[layer][gy * self.nx + gx] = 0
            path = self._astar(blocked, vblocked, (0, *start), (0, *goal))
            if path is None:
                path = self._astar(blocked, vblocked, (1, *start), (1, *goal))
            if path is None:
                raise RuntimeError(f"{self.board.GetFileName()}: no pude rutear {netname} {base}->{target}")
            self._emit_path(netname, net, base, target, path)

        self._mark_route_obstacles(netname)

    def _emit_path(self, netname, net, base, target, path) -> None:
        # path: lista de (layer, ix, iy)
        pts = [(l, ix * GRID, iy * GRID) for l, ix, iy in path]
        # tramo inicial desde el centro exacto del pad
        l0 = pts[0][0]
        self._add_track(netname, net, l0, base[0], base[1], pts[0][1], pts[0][2])

        def sign(v: float) -> int:
            return (v > 1e-9) - (v < -1e-9)

        l0, x0, y0 = pts[0]
        i = 1
        while i < len(pts):
            l, x, y = pts[i]
            if l != l0 and abs(x - x0) < 1e-9 and abs(y - y0) < 1e-9:
                # si el cambio de capa cae dentro de un pad THT, no hace
                # falta via: el barril del pad ya une ambas caras.
                near = (math.hypot(x0 - base[0], y0 - base[1]) < 1.6 or
                        math.hypot(x0 - target[0], y0 - target[1]) < 1.6)
                if not near:
                    self._add_via(netname, net, x0, y0)
                l0 = l
                i += 1
                continue
            # extender la corrida recta
            d = (sign(x - x0), sign(y - y0))
            j = i
            while j + 1 < len(pts):
                l2, x2, y2 = pts[j + 1]
                if l2 != l0:
                    break
                d2 = (sign(x2 - x), sign(y2 - y))
                if d2 != d:
                    break
                j += 1
                x, y = x2, y2
            self._add_track(netname, net, l0, x0, y0, x, y)
            x0, y0 = x, y
            i = j + 1
        # tramo final al centro del pad
        l3, x3, y3 = pts[-1]
        self._add_track(netname, net, l3, x3, y3, target[0], target[1])

    def _add_track(self, netname, net, layer, x1, y1, x2, y2) -> None:
        if abs(x1 - x2) < 1e-6 and abs(y1 - y2) < 1e-6:
            return
        t = pcbnew.PCB_TRACK(self.board)
        t.SetStart(vec(x1, y1))
        t.SetEnd(vec(x2, y2))
        t.SetWidth(mm(TRACK_W))
        t.SetLayer(pcbnew.F_Cu if layer == 0 else pcbnew.B_Cu)
        t.SetNet(net)
        self.board.Add(t)
        self.tracks.append((layer, x1, y1, x2, y2, netname))

    def _add_via(self, netname, net, x, y) -> None:
        key = (round(x, 2), round(y, 2))
        if key in self.via_points:
            return
        self.via_points.add(key)
        v = pcbnew.PCB_VIA(self.board)
        v.SetPosition(vec(x, y))
        v.SetWidth(mm(VIA_D))
        v.SetDrill(mm(VIA_DRILL))
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        v.SetViaType(pcbnew.VIATYPE_THROUGH)
        v.SetNet(net)
        self.board.Add(v)
        self.vias.append((x, y, netname))

    def _mark_route_obstacles(self, netname) -> None:
        # las pistas de esta net ya quedaron registradas en self.tracks; no
        # hace falta nada extra porque _build_blocked las ignora por nombre.
        return

    # -- cierre ------------------------------------------------------------
    def finish(self, path: Path) -> None:
        self.zone("GND", pcbnew.F_Cu)
        self.zone("GND", pcbnew.B_Cu)
        pcbnew.ZONE_FILLER(self.board).Fill(self.board.Zones())
        pcbnew.SaveBoard(str(path), self.board)
        print(f"escrito {path}")

    def dump(self) -> None:
        for ref, fp in self.fps.items():
            for pad in fp.Pads():
                p = pad.GetPosition()
                print(f"{ref:5s} pad {pad.GetNumber():>2s} "
                      f"({pcbnew.ToMM(p.x):7.2f}, {pcbnew.ToMM(p.y):7.2f})")

    def prepare(self) -> None:
        """Recolecta obstaculos fijos de pads (incluye agujeros de montaje)."""
        self.pad_obstacles = []
        for fp in self.board.GetFootprints():
            for pad in fp.Pads():
                pos = pad.GetPosition()
                size = pad.GetSize()
                drill = pad.GetDrillSize()
                self.pad_obstacles.append(
                    (pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y),
                     pcbnew.ToMM(size.x) / 2.0, pcbnew.ToMM(size.y) / 2.0,
                     pad.GetNetname() or "--", pcbnew.ToMM(drill.x) / 2.0))


# --------------------------------------------------------------------------
# Gateway
# --------------------------------------------------------------------------

def gateway(dump: bool = False) -> PCB:
    p = PCB("gateway", 160, 100, HERE / "gateway" / "gateway.kicad_pcb")
    fpg = gen_sch.FP

    p.place("U1", fpg["ESP32"], 112, 52, 0, {
        "1": "+3V3", "14": "GND", "19": "+5V", "32": "GND", "38": "GND",
        "28": "NANO_RX_ESP", "27": "ESP_RX",
        "33": "I2C_SDA", "36": "I2C_SCL",
    })
    p.place("J1", fpg["TERM2"], 14, 14, 0, {"1": "VIN_F", "2": "GND"})
    p.place("F1", fpg["FUSE"], 28, 10, 0, {"1": "VIN_F", "2": "+5V"})
    p.place("D1", fpg["D"], 28, 24, 0, {"1": "+5V", "2": "GND"})
    p.place("D2", fpg["D_DO15"], 28, 34, 0, {"1": "+5V", "2": "GND"})
    p.place("C1", fpg["CP"], 28, 46, 0, {"1": "+5V", "2": "GND"})
    p.place("C2", fpg["C"], 28, 58, 0, {"1": "+5V", "2": "GND"})
    p.place("R3", fpg["R"], 28, 70, 0, {"1": "+5V", "2": "LED_A"})
    p.place("D3", fpg["LED"], 28, 82, 180, {"1": "GND", "2": "LED_A"})

    p.place("R1", fpg["R"], 140, 22, 0, {"1": "NANO_TX", "2": "ESP_RX"})
    p.place("R2", fpg["R"], 140, 30, 0, {"1": "ESP_RX", "2": "GND"})
    p.place("R4", fpg["R"], 140, 38, 0, {"1": "NANO_RX_ESP", "2": "NANO_RX"})

    p.place("J2", fpg["J5"], 132, 90, 0, {
        "1": "+5V", "2": "GND", "3": "NANO_TX", "4": "NANO_RX", "5": "GND"})
    p.place("J3", fpg["J4"], 140, 62, 0, {
        "1": "+3V3", "2": "GND", "3": "I2C_SDA", "4": "I2C_SCL"})

    for i, (x, y) in enumerate([(6, 6), (154, 6), (6, 94), (154, 94)], 1):
        p.mount(f"H{i}", x, y)

    p.check_against(gen_sch.build_gateway())

    if dump:
        p.dump()
        return p
    return p


# --------------------------------------------------------------------------
# Garita
# --------------------------------------------------------------------------

def garita(dump: bool = False) -> PCB:
    p = PCB("garita", 120, 80, HERE / "garita" / "garita.kicad_pcb")
    fpg = gen_sch.FP

    p.place("U1", fpg["NANO"], 78.74, 36.83, 270, {
        "1": "NANO_TX", "2": "NANO_RX", "4": "GND", "5": "DHT_DATA",
        "17": "+3V3", "23": "SDA", "24": "SCL", "27": "+5V", "29": "GND",
    })
    p.place("J1", fpg["J5"], 14, 10, 0, {
        "1": "+5V", "2": "GND", "3": "NANO_TX", "4": "NANO_RX", "5": "GND"})
    p.place("J2", fpg["J3"], 40, 10, 0, {
        "1": "+5V", "2": "DHT_DATA", "3": "GND"})
    p.place("J3", fpg["J4"], 62, 10, 0, {
        "1": "+5V", "2": "GND", "3": "SDA", "4": "SCL"})
    p.place("J4", fpg["J4"], 86, 10, 0, {
        "1": "BH_VCC", "2": "GND", "3": "SDA", "4": "SCL"})
    p.place("JP1", fpg["HDR3"], 104, 30, 0, {
        "1": "+5V", "2": "BH_VCC", "3": "+3V3"})

    p.place("R1", fpg["R"], 36, 22, 0, {"1": "+5V", "2": "DHT_DATA"})
    p.place("R2", fpg["R"], 52, 22, 0, {"1": "+3V3", "2": "SDA"})
    p.place("R3", fpg["R"], 52, 27, 0, {"1": "+3V3", "2": "SCL"})
    p.place("C1", fpg["CP"], 16, 30, 0, {"1": "+5V", "2": "GND"})
    p.place("C2", fpg["C"], 16, 42, 0, {"1": "+5V", "2": "GND"})
    p.place("R4", fpg["R"], 16, 56, 0, {"1": "+5V", "2": "LED_A"})
    p.place("D1", fpg["LED"], 16, 66, 180, {"1": "GND", "2": "LED_A"})

    for i, (x, y) in enumerate([(6, 6), (114, 6), (6, 74), (114, 74)], 1):
        p.mount(f"H{i}", x, y)

    p.check_against(gen_sch.build_garita())

    if dump:
        p.dump()
        return p
    return p


# --------------------------------------------------------------------------

GW_ORDER = ["NANO_TX", "NANO_RX_ESP", "NANO_RX", "ESP_RX", "LED_A",
            "I2C_SDA", "I2C_SCL", "VIN_F", "+3V3", "+5V"]

GT_ORDER = ["DHT_DATA", "NANO_TX", "NANO_RX", "SDA", "SCL", "BH_VCC",
            "LED_A", "+3V3", "+5V"]


def build(p: PCB, order: list[str], path: Path) -> None:
    p.prepare()
    by_net = p.collect()
    for name in order:
        pads = by_net.get(name, [])
        try:
            p.route_net(name, pads)
            print(f"  {name:12s} {len(pads)} pads")
        except RuntimeError as e:
            print(f"  FALLO {e}")
            raise
    p.finish(path)


def main() -> None:
    dump = "--dump" in sys.argv
    if dump:
        print("===== GATEWAY =====")
        gateway(dump=True)
        print("===== GARITA =====")
        garita(dump=True)
        return
    print("gateway")
    gw = gateway()
    build(gw, GW_ORDER, HERE / "gateway" / "gateway.kicad_pcb")
    print("garita")
    gt = garita()
    build(gt, GT_ORDER, HERE / "garita" / "garita.kicad_pcb")


if __name__ == "__main__":
    main()
