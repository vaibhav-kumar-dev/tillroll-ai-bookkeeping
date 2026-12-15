"""Matches documents to bank lines and lists bank lines with no receipt."""
from __future__ import annotations

import re
from datetime import date

STOP = {"the", "and", "inc", "llc", "co", "card", "ach", "debit", "austin", "tx", "intl", "wire", "out"}


def words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", text.lower()) if len(w) >= 3 and w not in STOP}


def days(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def score(doc: dict, line: dict) -> tuple[float, str] | None:
    f = doc["fields"]
    vendor = f["vendor"]["value"] or ""
    paid = -line["amount"]
    if paid <= 0:
        return None
    name = len(words(vendor) & words(line["desc"])) / max(1, len(words(vendor)))
    when = f["date"]["value"]
    if when:
        gap = days(when, line["date"])
        if gap < -2 or gap > 10:
            return None
        date_score = 1 - abs(gap) / 11
    else:
        date_score = 0.3
    total = f["total"]["value"]
    lines_total = doc.get("expected_total")
    currency = f["currency"]["value"]
    if currency == "USD":
        if total is not None and abs(total - paid) <= 0.005:
            return 0.55 + 0.25 * date_score + 0.2 * name, "exact"
        if lines_total is not None and abs(lines_total - paid) <= 0.005 and name >= 0.5:
            return 0.5 + 0.25 * date_score + 0.25 * name, "lines match bank"
        if total is not None:
            return None
    elif total is not None:
        rate = paid / total
        if 0.55 <= rate <= 0.95 and name >= 0.5:
            return 0.45 + 0.25 * date_score + 0.3 * name, "fx"
        return None
    if name >= 0.5:
        return 0.35 + 0.25 * date_score + 0.4 * name, "from bank"
    return None


def reconcile(docs: list[dict], bank: list[dict], no_receipt_rules: list[tuple[str, str]]) -> None:
    pairs = []
    for doc in docs:
        doc["match"] = None
        if doc["status"] in ("duplicate", "discarded"):
            continue
        for line in bank:
            s = score(doc, line)
            if s:
                pairs.append((s[0], s[1], doc, line))
    used_docs, used_lines = set(), set()
    for s, kind, doc, line in sorted(pairs, key=lambda p: -p[0]):
        if s < 0.6 or doc["id"] in used_docs or line["id"] in used_lines:
            continue
        used_docs.add(doc["id"])
        used_lines.add(line["id"])
        total = doc["fields"]["total"]["value"]
        match = {"bank_id": line["id"], "date": line["date"], "desc": line["desc"],
                 "usd": round(-line["amount"], 2), "kind": kind, "score": round(s, 2)}
        if kind == "fx":
            match["rate"] = round(-line["amount"] / total, 4)
        doc["match"] = match
        line["doc_id"] = doc["id"]
    for line in bank:
        if "doc_id" in line:
            line["status"] = "matched"
            continue
        line["doc_id"] = None
        rule = next((acct for word, acct in no_receipt_rules if word in line["desc"]), None)
        if rule:
            line["status"] = "no receipt needed"
            line["account"] = rule
        else:
            line["status"] = "missing receipt"
