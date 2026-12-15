"""Checks that decide whether a document can post on its own.

Each problem comes back as a blocker with a plain-language explanation and,
where the answer is clear, a one-click fix. A blocker is closed by the
matching key in the reviewer's patch (date, total, usd_total, account, note,
keep_in_period) or by the action discard / move.
"""
from __future__ import annotations

from datetime import date


def money(v: float) -> str:
    return f"{v:,.2f}"


def nice_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return d.strftime("%b ") + str(d.day) + d.strftime(", %Y")


def expected_total(fields: dict, items: list[dict], patch: dict | None = None) -> float | None:
    base = fields["subtotal"]["value"]
    if base is None and items:
        base = round(sum(i["amount"] for i in items), 2)
    if base is None:
        return None
    return round(base + (fields["tax"]["value"] or 0) + (fields["tip"]["value"] or 0), 2)


def effective(doc: dict, patch: dict) -> dict:
    f = doc["fields"]
    total = patch.get("total", f["total"]["value"])
    currency = f["currency"]["value"]
    usd = patch.get("usd_total", total if currency == "USD" else None)
    return {
        "vendor": f["vendor"]["value"],
        "date": patch.get("date", f["date"]["value"]),
        "total": total,
        "currency": currency,
        "usd_total": usd,
        "account": patch.get("account", doc["category"]["account"]),
        "note": (patch.get("note") or "").strip(),
    }


def blockers(doc: dict, patch: dict, period: str, account_names: dict) -> list[dict]:
    """Open problems for this document once the reviewer's patch is applied."""
    f = doc["fields"]
    eff = effective(doc, patch)
    out: list[dict] = []
    match = doc.get("match")

    if doc.get("dup_of"):
        out.append({"type": "duplicate", "title": "Already in your books",
                    "detail": f"Same invoice number {f['reference']['value']} as {doc['dup_file']}, "
                              "which is already posted.",
                    "fix": {"label": "Discard this copy", "action": "discard"}})
        return out

    if eff["date"] is None:
        out.append({"type": "date", "title": "No date found",
                    "detail": "Type the date printed on the document.", "needs": "date"})
    elif f["date"].get("alts") and "date" not in patch:
        a, b = f["date"]["alts"]
        why = f["date"].get("note", "")
        bank = f" The payment left the bank on {nice_date(match['date'])}." if match else ""
        out.append({"type": "date", "title": "The date can be read two ways",
                    "detail": f"{f['date']['raw']} could be {nice_date(a)} or {nice_date(b)}. {why}.{bank}",
                    "options": [{"label": nice_date(a), "patch": {"date": a}},
                                {"label": nice_date(b), "patch": {"date": b}}]})

    exp = expected_total(f, doc["items"])
    if eff["total"] is None:
        detail = "The total is smudged and could not be read."
        fix = None
        if exp is not None:
            parts = f"Subtotal {money(f['subtotal']['value'])}" if f["subtotal"]["value"] is not None else "The items"
            if f["tax"]["value"]:
                parts += f" + tax {money(f['tax']['value'])}"
            detail += f" {parts} = {money(exp)}."
            if match and abs(match["usd"] - exp) < 0.005:
                detail += f" The bank shows {money(match['usd'])} paid on {nice_date(match['date'])}."
            fix = {"label": f"Use ${money(exp)}", "patch": {"total": exp}}
        out.append({"type": "total", "title": "Total not readable", "detail": detail, "fix": fix,
                    "needs": "total"})
    elif exp is not None and abs(exp - eff["total"]) > 0.005:
        detail = (f"The lines add up to {money(exp)}, but the document says {money(eff['total'])}.")
        if match and abs(match["usd"] - exp) < 0.005:
            detail += f" The card was charged {money(match['usd'])}, so the printed total is a typo."
        out.append({"type": "math", "title": "Numbers do not add up", "detail": detail,
                    "fix": {"label": f"Use ${money(exp)}", "patch": {"total": exp}}, "needs": "total"})

    if eff["date"] and eff["date"][:7] < period and not patch.get("keep_in_period"):
        bank = f" The charge reached the bank on {nice_date(match['date'])}." if match else ""
        out.append({"type": "period", "title": "Dated before this month",
                    "detail": f"Dated {nice_date(eff['date'])}, and that month is already closed.{bank}",
                    "options": [{"label": "Post in this month", "patch": {"keep_in_period": True}},
                                {"label": "Send to last month", "action": "move"}]})

    if eff["currency"] != "USD" and eff["usd_total"] is None:
        detail = f"The invoice is in {eff['currency']} {money(eff['total'] or 0)}."
        fix = None
        if match and match["kind"] == "fx":
            detail += (f" The wire on {nice_date(match['date'])} was ${money(match['usd'])}, "
                       f"a rate of {match['rate']}.")
            fix = {"label": f"Book ${money(match['usd'])}", "patch": {"usd_total": match["usd"]}}
        out.append({"type": "fx", "title": "Needs the US dollar amount", "detail": detail, "fix": fix,
                    "needs": "usd_total"})

    if doc["category"]["conf"] < 0.9 and "account" not in patch:
        code = doc["category"]["account"]
        name = account_names.get(code, code)
        out.append({"type": "account", "title": "Pick the account", "detail": doc["category"]["reason"],
                    "fix": {"label": f"Use {name} and remember {eff['vendor']}",
                            "patch": {"account": code, "remember": True}}, "needs": "account"})

    if eff["account"] == "6600" and not eff["note"]:
        out.append({"type": "purpose", "title": "Add who and why",
                    "detail": "Meals are 50% deductible only with a business purpose and who attended.",
                    "needs": "note"})
    return out
