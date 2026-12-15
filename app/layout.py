"""Turns a short description of a receipt or invoice into OCR-style tokens.

Each token has its text and a box (x, y, w, h) on the page, plus how it is
anchored (l, r or c), which is what an OCR step such as Tesseract, Textract or
Document AI gives you. The extractor only ever sees these tokens.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Token:
    id: str
    text: str
    x: float
    y: float
    w: float
    h: float
    a: str = "l"  # anchor: l, r or c

    def as_dict(self) -> dict:
        return {"id": self.id, "text": self.text, "x": round(self.x, 1), "y": round(self.y, 1),
                "w": round(self.w, 1), "h": self.h, "a": self.a}


@dataclass
class Page:
    kind: str  # receipt or invoice
    width: int
    tokens: list[Token] = field(default_factory=list)
    height: int = 0
    _y: float = 0

    def _width_of(self, text: str, h: float) -> float:
        per_char = 0.6 if self.kind == "receipt" else 0.52
        return len(text) * h * per_char

    def put(self, text: str, x: float, y: float, h: float, a: str = "l") -> Token:
        w = self._width_of(text, h)
        if a == "r":
            x = x - w
        elif a == "c":
            x = (self.width - w) / 2
        tok = Token(f"t{len(self.tokens) + 1}", text, x, y, w, h, a)
        self.tokens.append(tok)
        return tok

    def as_dict(self) -> dict:
        return {"kind": self.kind, "width": self.width, "height": int(self.height),
                "tokens": [t.as_dict() for t in self.tokens]}


def money(v: float) -> str:
    return f"{v:,.2f}"


def receipt(spec: dict) -> Page:
    """Narrow till-roll receipt in a monospace font."""
    p = Page("receipt", 340)
    y = 26.0
    for i, line in enumerate(spec["header"]):
        h = 20 if i == 0 else 12
        p.put(line, 0, y, h, "c")
        y += h + 8
    y += 6
    p.put(spec["printed_date"], 20, y, 12)
    if spec.get("time"):
        p.put(spec["time"], 320, y, 12, "r")
    y += 22
    if spec.get("ref"):
        p.put(f"Receipt #{spec['ref']}", 20, y, 12)
        y += 22
    p.put("-" * 32, 0, y, 12, "c")
    y += 20
    for desc, qty, unit in spec["items"]:
        amount = round(qty * unit, 2)
        p.put(desc, 20, y, 12)
        p.put(money(amount), 320, y, 12, "r")
        y += 18
        if qty != 1:
            p.put(f"  {qty:g} @ {money(unit)}", 20, y, 11)
            y += 18
    p.put("-" * 32, 0, y, 12, "c")
    y += 22
    for label, value in spec["totals"]:
        h = 14 if label.startswith("TOTAL") else 12
        p.put(label, 20, y, h)
        p.put(value if isinstance(value, str) else money(value), 320, y, h, "r")
        y += h + 8
    y += 8
    for line in spec.get("footer", []):
        p.put(line, 20 if "*" in line else 0, y, 12, "l" if "*" in line else "c")
        y += 20
    p.height = y + 24
    return p


def invoice(spec: dict) -> Page:
    """Letter-style supplier invoice."""
    p = Page("invoice", 700)
    p.put(spec["header"][0], 40, 44, 24)
    y = 80.0
    for line in spec["header"][1:]:
        p.put(line, 40, y, 12)
        y += 18
    p.put("INVOICE", 660, 44, 22, "r")
    my = 84.0
    for label, value in spec["meta"]:
        p.put(label, 440, my, 12)
        p.put(value, 660, my, 12, "r")
        my += 20
    y = max(y, my) + 24
    p.put("Bill to", 40, y, 11)
    p.put("Larkspur Coffee Roasters", 40, y + 18, 13)
    p.put("2207 E Cesar Chavez St, Austin TX", 40, y + 36, 12)
    y += 82
    p.put("Description", 40, y, 11)
    p.put("Qty", 420, y, 11, "r")
    p.put("Unit price", 540, y, 11, "r")
    p.put("Amount", 660, y, 11, "r")
    y += 28
    for desc, qty, unit in spec["items"]:
        amount = round(qty * unit, 2)
        p.put(desc, 40, y, 13)
        p.put(f"{qty:g}", 420, y, 13, "r")
        p.put(money(unit), 540, y, 13, "r")
        p.put(money(amount), 660, y, 13, "r")
        y += 26
    y += 14
    for label, value in spec["totals"]:
        big = label.upper() in ("AMOUNT DUE", "TOTAL DUE", "TOTAL", "TOTAL CAD")
        h = 15 if big else 13
        p.put(label, 440, y, h)
        p.put(value if isinstance(value, str) else money(value), 660, y, h, "r")
        y += h + 12
    y += 18
    for line in spec.get("footer", []):
        p.put(line, 40, y, 12)
        y += 20
    p.height = y + 30
    return p


def build(spec: dict) -> Page:
    return receipt(spec) if spec["kind"] == "receipt" else invoice(spec)
