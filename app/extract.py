"""Rules extractor: reads vendor, date, reference, amounts and payment from
OCR tokens. Every value keeps the ids of the tokens it came from, so the
review screen can show exactly where it was read.
"""
from __future__ import annotations

import re
from datetime import date

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
KEEP_UPPER = {"POS", "LLC", "USA", "TX", "BC", "CA", "UK", "IT"}
DAY_FIRST_PLACES = re.compile(r"\b(Canada|United Kingdom|Australia|New Zealand)\b")

LABELS = [
    ("subtotal", re.compile(r"^sub\s*-?\s*total\b", re.I)),
    ("tip", re.compile(r"\b(tip|gratuity)\b", re.I)),
    ("tax", re.compile(r"\b(tax|taxes|gst|hst|pst|vat)\b", re.I)),
    ("total", re.compile(r"^(amount due|balance due|total due|total)\b", re.I)),
]
FUZZY_TOTAL = re.compile(r"^t[o0]t.?l\b", re.I)


def parse_money(text: str) -> float | None:
    t = re.sub(r"(CA\$|C\$|US\$|\$|CAD|USD)", "", text).replace(" ", "")
    if re.fullmatch(r"-?(\d{1,3}(,\d{3})+|\d+)\.\d{2}", t):
        return float(t.replace(",", ""))
    return None


def lines_of(page: dict) -> list[list[dict]]:
    """Group tokens that sit on the same baseline (within a few pixels)."""
    rows: list[list[dict]] = []
    for tok in sorted(page["tokens"], key=lambda t: (t["y"], t["x"])):
        if rows and abs(rows[-1][0]["y"] - tok["y"]) <= 3:
            rows[-1].append(tok)
        else:
            rows.append([tok])
    return [sorted(r, key=lambda t: t["x"]) for r in rows]


def nice_name(text: str) -> str:
    out = []
    for w in text.split():
        if w in KEEP_UPPER or not any(c.isalpha() for c in w):
            out.append(w)
        elif w.isupper():
            out.append(w.capitalize())
        else:
            out.append(w)
    return " ".join(out)


def field(value, conf: float, src: list[str], raw: str | None = None, **extra) -> dict:
    out = {"value": value, "conf": round(conf, 2), "src": src}
    if raw is not None:
        out["raw"] = raw
    out.update(extra)
    return out


def find_vendor(page: dict, known: list[str]) -> dict:
    top = [t for t in page["tokens"] if t["y"] < page["height"] * 0.2]
    if not top:
        return field(None, 0, [])
    best = max(top, key=lambda t: (t["h"], -t["y"]))
    name = nice_name(best["text"])
    for k in known:
        if k.lower() == name.lower() or k.lower() == best["text"].lower():
            return field(k, 0.98, [best["id"]], best["text"])
    return field(name, 0.95, [best["id"]], best["text"])


DATE_NUM = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
DATE_NAME = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? (\d{1,2}), (\d{4})\b", re.I)
DATE_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")


def _safe(y: int, m: int, d: int) -> str | None:
    try:
        return date(y, m, d).isoformat()
    except ValueError:
        return None


def find_date(page: dict, rows: list[list[dict]]) -> dict:
    text = " ".join(t["text"] for t in page["tokens"])
    day_first = bool(DAY_FIRST_PLACES.search(text))
    found = []
    for row in rows:
        labelled = any(t["text"].strip().lower() in ("date", "invoice date", "date:") for t in row)
        for tok in row:
            for m in DATE_NAME.finditer(tok["text"]):
                iso = _safe(int(m.group(3)), MONTHS[m.group(1)[:3].lower()], int(m.group(2)))
                if iso:
                    found.append((0 if labelled else 1, tok["y"], field(iso, 0.97, [tok["id"]], m.group(0))))
            for m in DATE_ISO.finditer(tok["text"]):
                iso = _safe(int(m.group(1)), int(m.group(2)), int(m.group(3)))
                if iso:
                    found.append((0 if labelled else 1, tok["y"], field(iso, 0.97, [tok["id"]], m.group(0))))
            for m in DATE_NUM.finditer(tok["text"]):
                a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
                month_first = _safe(y, a, b)
                day_first_iso = _safe(y, b, a)
                pick = day_first_iso if day_first else month_first
                if not pick:
                    pick = month_first or day_first_iso
                if not pick:
                    continue
                other = month_first if pick == day_first_iso else day_first_iso
                if a <= 12 and b <= 12 and a != b and day_first and other:
                    f = field(pick, 0.6, [tok["id"]], m.group(0), alts=[pick, other],
                              note="Day first, because the vendor is outside the US")
                else:
                    f = field(pick, 0.97, [tok["id"]], m.group(0))
                found.append((0 if labelled else 1, tok["y"], f))
    if not found:
        return field(None, 0, [])
    return min(found, key=lambda f: (f[0], f[1]))[2]


def find_reference(rows: list[list[dict]]) -> dict:
    for row in rows:
        joined = " ".join(t["text"] for t in row)
        m = re.match(r"^(Invoice|Receipt)\s*#\s*:?\s*([A-Z0-9][A-Z0-9-]+)", joined, re.I)
        if m:
            return field(m.group(2), 0.97, [t["id"] for t in row])
    return field(None, 0, [])


def find_amounts(page: dict, rows: list[list[dict]]) -> tuple[dict, list[dict]]:
    width = page["width"]
    found: dict[str, list[tuple]] = {}
    items: list[dict] = []
    first_total_y = None
    pending = []
    for row in rows:
        right = [t for t in row if t["x"] + t["w"] > width * 0.8]
        if not right:
            continue
        amt_tok = max(right, key=lambda t: t["x"] + t["w"])
        label_toks = [t for t in row if t is not amt_tok]
        label = " ".join(t["text"] for t in label_toks).strip()
        kind, fuzzy = None, False
        for name, rx in LABELS:
            if rx.search(label):
                kind = name
                break
        if kind is None and FUZZY_TOTAL.search(label):
            kind, fuzzy = "total", True
        if kind:
            if first_total_y is None:
                first_total_y = row[0]["y"]
            value = parse_money(amt_tok["text"])
            strength = 2 if re.search(r"amount due|balance due|total due", label, re.I) else 1
            found.setdefault(kind, []).append((strength, row[0]["y"], value, amt_tok, label_toks, fuzzy))
        else:
            value = parse_money(amt_tok["text"])
            if value is not None and label:
                pending.append({"desc": label_toks[0]["text"] if label_toks else label, "amount": value,
                                "y": row[0]["y"], "src": [t["id"] for t in row]})
    for it in pending:
        if first_total_y is None or it["y"] < first_total_y:
            items.append({k: it[k] for k in ("desc", "amount", "src")})

    out = {}
    for kind in ("subtotal", "tax", "tip", "total"):
        cands = found.get(kind)
        if not cands:
            out[kind] = field(None, 0, [])
            continue
        strength, _, value, tok, label_toks, fuzzy = max(cands, key=lambda c: (c[0], c[1]))
        src = [t["id"] for t in label_toks] + [tok["id"]]
        if value is None:
            out[kind] = field(None, 0.2, src, tok["text"], note="Printed amount could not be read")
        else:
            out[kind] = field(value, 0.8 if fuzzy else 0.97, src, tok["text"])
    return out, items


CARD = re.compile(r"\b(VISA|MASTERCARD|AMEX|DISCOVER)\b\s*\*+\s*(\d{4})", re.I)


def find_payment(page: dict) -> dict:
    for tok in page["tokens"]:
        m = CARD.search(tok["text"])
        if m:
            brand = m.group(1).capitalize() if m.group(1).upper() != "AMEX" else "Amex"
            return field(f"{brand} {m.group(2)}", 0.97, [tok["id"]])
    for tok in page["tokens"]:
        if re.search(r"\bACH\b", tok["text"]):
            return field("ACH", 0.9, [tok["id"]])
        if re.search(r"\bwire\b", tok["text"], re.I):
            return field("Wire", 0.9, [tok["id"]])
    return field(None, 0, [])


def find_currency(page: dict) -> dict:
    for tok in page["tokens"]:
        if re.search(r"\bCAD\b|C\$|CA\$", tok["text"]):
            return field("CAD", 0.97, [tok["id"]])
        if re.search(r"€|\bEUR\b", tok["text"]):
            return field("EUR", 0.97, [tok["id"]])
        if re.search(r"£|\bGBP\b", tok["text"]):
            return field("GBP", 0.97, [tok["id"]])
    return field("USD", 0.95, [])


def extract(page: dict, known_vendors: list[str]) -> dict:
    rows = lines_of(page)
    amounts, items = find_amounts(page, rows)
    fields = {
        "vendor": find_vendor(page, known_vendors),
        "date": find_date(page, rows),
        "reference": find_reference(rows),
        "currency": find_currency(page),
        **amounts,
        "payment": find_payment(page),
    }
    return {"fields": fields, "items": items, "engine": "rules"}
