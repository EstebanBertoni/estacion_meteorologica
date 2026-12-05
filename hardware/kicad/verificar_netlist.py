#!/usr/bin/env python3
"""Compara el netlist exportado del esquemático con las nets del PCB.

Uso:
    py -3 verificar_netlist.py

Requiere que existan gateway/gateway.net y garita/garita.net, generados con:

    kicad-cli sch export netlist --format kicadsexpr \
        -o gateway/gateway.net gateway/gateway.kicad_sch
    kicad-cli sch export netlist --format kicadsexpr \
        -o garita/garita.net garita/garita.kicad_sch

Debe ejecutarse con el Python que trae KiCad (incluye pcbnew), por ejemplo:
    "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" verificar_netlist.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pcbnew

HERE = Path(__file__).resolve().parent


def parse_netlist(path: Path) -> dict[tuple[str, str], str]:
    text = path.read_text(encoding="utf-8", errors="replace")
    i = text.index("(nets")
    block = text[i:]
    node: dict[tuple[str, str], str] = {}
    for chunk in re.split(r"\n\t\t\(net\s*\n", block)[1:]:
        m = re.search(r'\(name "([^"]+)"\)', chunk)
        if not m:
            continue
        name = m.group(1)
        if name.startswith("unconnected-"):
            continue
        for ref, pin in re.findall(r'\(ref "([^"]+)"\)\s*\(pin "([^"]+)"\)', chunk):
            node[(ref, pin)] = name
    return node


def board_nets(path: Path) -> dict[tuple[str, str], set[str]]:
    board = pcbnew.LoadBoard(str(path))
    out: dict[tuple[str, str], set[str]] = {}
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        for pad in fp.Pads():
            num = pad.GetNumber()
            if not num:
                continue
            out.setdefault((ref, num), set()).add(pad.GetNetname())
    return out


def check(name: str, net_path: Path, pcb_path: Path) -> int:
    if not net_path.exists():
        print(f"{name}: falta {net_path.name}; exportar el netlist primero")
        return 1
    expected = parse_netlist(net_path)
    actual = board_nets(pcb_path)
    bad = 0
    for key, net in sorted(expected.items()):
        got = actual.get(key, set())
        if got != {net}:
            print(f"  {name}: {key[0]} pin {key[1]} -> netlist {net!r}, PCB {sorted(got)}")
            bad += 1
    extra = 0
    for key, nets in sorted(actual.items()):
        nets = {n for n in nets if n}
        if not nets:
            continue
        if key not in expected:
            print(f"  {name}: {key[0]} pin {key[1]} tiene net(s) {sorted(nets)} "
                  f"pero no está en el netlist")
            extra += 1
    print(f"{name}: {len(expected)} nodos, {bad} discrepancias, "
          f"{extra} pads con net sobrante")
    return bad + extra


def main() -> int:
    errs = 0
    errs += check("gateway", HERE / "gateway" / "gateway.net",
                  HERE / "gateway" / "gateway.kicad_pcb")
    errs += check("garita", HERE / "garita" / "garita.net",
                  HERE / "garita" / "garita.kicad_pcb")
    print("OK" if errs == 0 else f"{errs} PROBLEMAS")
    return 0 if errs == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
