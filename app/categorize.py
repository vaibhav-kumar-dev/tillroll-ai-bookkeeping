"""Picks the account for a document: your vendor rules first, then words on
the document, then "Ask my accountant"."""
from __future__ import annotations

import re

KEYWORDS = [
    (r"milk|flour|sugar|syrup|lemon|butter|cream", "5010"),
    (r"green coffee|huila|beans", "5020"),
    (r"cup|lid|sleeve", "5030"),
    (r"flyer|menu board|print|banner", "6100"),
    (r"bracket|screw|drill|paint|roller|repair", "6200"),
    (r"software|hosting|subscription|plan\b", "6300"),
    (r"kwh|electric|recycling|waste|water", "6400"),
    (r"fiber|internet|phone|static ip", "6450"),
    (r"insurance|premium|liability", "6500"),
    (r"breakfast|lunch|dinner|latte|plate|meal", "6600"),
    (r"parking|toll", "6700"),
    (r"unleaded|diesel|fuel", "6710"),
]


def account_name(accounts: list[dict], code: str) -> str:
    return next((a["name"] for a in accounts if a["code"] == code), code)


def categorize(vendor: str | None, items: list[dict], rules: dict, accounts: list[dict]) -> dict:
    if vendor and vendor in rules:
        rule = rules[vendor]
        name = account_name(accounts, rule["account"])
        if rule.get("learned"):
            reason = f"You chose {name} for {vendor} this month."
            return {"account": rule["account"], "conf": 0.95, "source": "your rule", "reason": reason}
        times = rule.get("times", 1)
        reason = f"{vendor} went to {name} {times} times before."
        return {"account": rule["account"], "conf": 0.97, "source": "vendor history", "reason": reason}

    weights: dict[str, float] = {}
    words: dict[str, list[str]] = {}
    for item in items:
        for pattern, code in KEYWORDS:
            m = re.search(pattern, item["desc"], re.I)
            if m:
                weights[code] = weights.get(code, 0) + abs(item["amount"])
                words.setdefault(code, [])
                w = m.group(0).lower()
                if w not in words[code]:
                    words[code].append(w)
                break
    if weights:
        code = max(weights, key=weights.get)
        found = ", ".join(f'"{w}"' for w in words[code][:3])
        reason = f"New vendor. Suggested from the words {found} on the document."
        return {"account": code, "conf": 0.82, "source": "words on document", "reason": reason}
    return {"account": "6990", "conf": 0.3, "source": "no match",
            "reason": "No rule or familiar words. Parked in Ask my accountant."}
