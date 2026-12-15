"""Runs every document through extract -> duplicate check -> account ->
bank match -> checks, then applies the reviewer's decisions."""
from __future__ import annotations

import copy

from . import samples
from .categorize import account_name, categorize
from .checks import blockers, effective, expected_total
from .extract import extract
from .layout import build
from .reconcile import reconcile


def rules_from(learned: dict) -> dict:
    rules = {v: {"account": a, "times": n} for v, (a, n) in samples.VENDOR_RULES.items()}
    rules.update({v: {"account": a, "learned": True} for v, a in learned.items()})
    return rules


_AI_CACHE: dict[str, dict | None] = {}


def read_documents(learned: dict, ai=None) -> list[dict]:
    """Reads every sample document. `ai` is an optional second reader
    (see app/llm.py); its numbers only count when they are printed on the page."""
    rules = rules_from(learned)
    known = list(rules)
    docs = []
    for spec in samples.DOCS:
        page = build(spec).as_dict()
        ex = extract(page, known)
        if ai:
            from .llm import merge_ai
            if spec["id"] not in _AI_CACHE:
                _AI_CACHE[spec["id"]] = ai(page)
            ex = merge_ai(ex, _AI_CACHE[spec["id"]], page)
        docs.append({
            "id": spec["id"], "file": spec["file"], "via": spec["via"], "kind": spec["kind"],
            "faded": bool(spec.get("faded")), "page": page, "engine": ex["engine"],
            "fields": ex["fields"], "items": ex["items"],
        })
    return docs


def run(decisions: dict | None = None, learned: dict | None = None, ai=None) -> dict:
    decisions = decisions or {}
    learned = learned or {}
    rules = rules_from(learned)
    names = {a["code"]: a["name"] for a in samples.ACCOUNTS}
    period = samples.CLIENT["period"]
    docs = read_documents(learned, ai)

    seen: dict[tuple, dict] = {}
    for doc in docs:
        f = doc["fields"]
        vendor = (f["vendor"]["value"] or "").lower()
        key = (vendor, f["reference"]["value"]) if f["reference"]["value"] else \
              (vendor, f["date"]["value"], f["total"]["value"])
        if key in seen:
            doc["dup_of"], doc["dup_file"] = seen[key]["id"], seen[key]["file"]
        else:
            seen[key] = doc
        doc["expected_total"] = expected_total(f, doc["items"])
        doc["category"] = categorize(f["vendor"]["value"], doc["items"], rules, samples.ACCOUNTS)
        doc["status"] = "duplicate" if doc.get("dup_of") else "review"

    bank = [{"id": i, "date": d, "desc": desc, "amount": amt} for i, d, desc, amt in samples.BANK]
    reconcile(docs, bank, samples.NO_RECEIPT_RULES)

    for doc in docs:
        decision = decisions.get(doc["id"])
        patch = (decision or {}).get("patch", {})
        doc["decision"] = decision
        if decision and decision["action"] == "discard":
            doc["status"], doc["blockers"] = "discarded", []
            continue
        if decision and decision["action"] == "move":
            doc["status"], doc["blockers"] = "moved", []
            continue
        open_ = blockers(doc, patch, period, names)
        doc["blockers"] = open_
        if doc.get("dup_of"):
            doc["status"] = "duplicate"
        elif open_:
            doc["status"] = "review"
        else:
            doc["status"] = "posted"
            doc["posted_by"] = "you" if decision else ("your rule" if doc["category"]["source"] == "your rule"
                                                       else "auto")
            eff = effective(doc, patch)
            doc["posting"] = {"date": eff["date"], "account": eff["account"],
                              "account_name": account_name(samples.ACCOUNTS, eff["account"]),
                              "usd": eff["usd_total"], "note": eff["note"]}

    return {"client": samples.CLIENT, "accounts": samples.ACCOUNTS, "docs": docs, "bank": bank,
            "learned": learned, "summary": summarize(docs, bank)}


def summarize(docs: list[dict], bank: list[dict]) -> dict:
    by_account: dict[str, float] = {}
    for d in docs:
        if d["status"] == "posted":
            p = d["posting"]
            by_account[p["account"]] = round(by_account.get(p["account"], 0) + p["usd"], 2)
    for line in bank:
        if line["status"] == "no receipt needed":
            by_account[line["account"]] = round(by_account.get(line["account"], 0) - line["amount"], 2)
    counts = {s: sum(1 for d in docs if d["status"] == s)
              for s in ("posted", "review", "duplicate", "discarded", "moved")}
    counts["auto"] = sum(1 for d in docs if d.get("posted_by") in ("auto", "your rule"))
    missing = [b for b in bank if b["status"] == "missing receipt"]
    return {
        "by_account": [{"account": a, "name": account_name(samples.ACCOUNTS, a), "usd": v}
                       for a, v in sorted(by_account.items())],
        "total_usd": round(sum(by_account.values()), 2),
        "counts": counts,
        "missing_receipts": len(missing),
        "missing_usd": round(-sum(b["amount"] for b in missing), 2),
    }


def export_rows(state: dict) -> list[dict]:
    rows = []
    for d in state["docs"]:
        if d["status"] != "posted":
            continue
        f, p = d["fields"], d["posting"]
        rows.append({"date": p["date"], "vendor": f["vendor"]["value"], "account": p["account"],
                     "account_name": p["account_name"], "amount_usd": f"{p['usd']:.2f}",
                     "currency": f["currency"]["value"], "original_amount": f"{(f['total']['value'] or p['usd']):.2f}",
                     "reference": f["reference"]["value"] or "", "document": d["file"],
                     "posted_by": d["posted_by"], "note": p["note"]})
    for b in state["bank"]:
        if b["status"] == "no receipt needed":
            rows.append({"date": b["date"], "vendor": b["desc"].title(), "account": b["account"],
                         "account_name": account_name(samples.ACCOUNTS, b["account"]),
                         "amount_usd": f"{-b['amount']:.2f}", "currency": "USD",
                         "original_amount": f"{-b['amount']:.2f}", "reference": b["id"],
                         "document": "", "posted_by": "bank rule", "note": "No receipt needed"})
    return sorted(rows, key=lambda r: (r["date"], r["vendor"]))


def decide(decisions: dict, learned: dict, doc_id: str, action: str, patch: dict) -> tuple[bool, list[dict], dict]:
    """Checks a reviewer decision before saving it. Returns (ok, open blockers,
    learned rules after the decision)."""
    state = run(decisions, learned)
    doc = next((d for d in state["docs"] if d["id"] == doc_id), None)
    if doc is None:
        raise KeyError(doc_id)
    learned = copy.deepcopy(learned)
    if action in ("discard", "move"):
        return True, [], learned
    names = {a["code"]: a["name"] for a in samples.ACCOUNTS}
    open_ = blockers(doc, patch, samples.CLIENT["period"], names)
    if open_:
        return False, open_, learned
    if patch.get("remember") and patch.get("account"):
        learned[doc["fields"]["vendor"]["value"]] = patch["account"]
    return True, [], learned
