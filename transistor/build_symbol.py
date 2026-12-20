#!/usr/bin/env python
"""Opamp symbol (triangle) for ATELIER_REPRO/<CELL>. Pins: vinp (+) and vinn (-) left (P above N), vout right,
VDD and ibias on top, VSS at the bottom. Usage: build_symbol.py CELL"""
import sys
from virtuoso_bridge import VirtuosoClient
from virtuoso_bridge.virtuoso.symbol import (symbol_create_pin, symbol_create_line, symbol_create_label,
    symbol_create_polygon, symbol_create_instance_label, symbol_create_logical_label, symbol_create_selection_box,
    symbol_set_term_order)

cell = sys.argv[1]
c = VirtuosoClient.from_env()
with c.symbol.create("ATELIER_REPRO", cell) as s:
    # body: triangle from x=-1.0 to x=1.0
    s.add(symbol_create_polygon("device", "drawing", [(-1.0, -1.0), (-1.0, 1.0), (1.0, 0.0)]))
    # pin stubs
    for (x0, y0, x1, y1) in ((-1.5, 0.5, -1.0, 0.5), (-1.5, -0.5, -1.0, -0.5), (1.0, 0.0, 1.5, 0.0),
                             (0.0, 0.5, 0.0, 1.0), (-0.5, 0.75, -0.5, 1.0), (0.0, -0.5, 0.0, -1.0)):
        s.add(symbol_create_line("device", "drawing", [(x0, y0), (x1, y1)]))
    s.add(symbol_create_pin("vinp", -1.5, 0.5, direction="input", label_x=-0.9, label_y=0.5))
    s.add(symbol_create_pin("vinn", -1.5, -0.5, direction="input", label_x=-0.9, label_y=-0.5))
    s.add(symbol_create_pin("vout", 1.5, 0.0, direction="output", label_x=0.55, label_y=0.0, label_justification="centerRight"))
    s.add(symbol_create_pin("VDD", 0.0, 1.0, direction="inputOutput", label_x=0.06, label_y=0.62, label_justification="centerLeft"))
    s.add(symbol_create_pin("ibias", -0.5, 1.0, direction="input", label_x=-0.44, label_y=0.83, label_justification="centerLeft"))
    s.add(symbol_create_pin("VSS", 0.0, -1.0, direction="inputOutput", label_x=0.06, label_y=-0.62, label_justification="centerLeft"))
    s.add(symbol_create_label("device", "drawing", -0.62, 0.5, "+", "centerCenter", "R0", "stick", 0.125))
    s.add(symbol_create_label("device", "drawing", -0.62, -0.5, "-", "centerCenter", "R0", "stick", 0.125))
    s.add(symbol_create_instance_label(-1.0, 1.2))
    s.add(symbol_create_logical_label(-1.0, -1.25))
    s.add(symbol_create_selection_box(-1.5, -1.0, 1.5, 1.0))
    s.add(symbol_set_term_order(["vinp", "vinn", "vout", "VDD", "VSS", "ibias"]))
print(c.symbol.read_ports("ATELIER_REPRO", cell)["terms"])
