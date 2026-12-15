from fastapi.testclient import TestClient

from app import pipeline
from app.llm import merge_ai


def by_id(state):
    return {d["id"]: d for d in state["docs"]}


def test_reads_every_total_or_flags_it():
    docs = by_id(pipeline.run())
    totals = {i: d["fields"]["total"]["value"] for i, d in docs.items()}
    assert totals["d01"] == 465.20 and totals["d02"] == 392.95 and totals["d10"] == 278.62
    assert totals["d06"] == 919.00 and docs["d06"]["fields"]["currency"]["value"] == "CAD"
    assert totals["d12"] == 127.47          # printed with a typo
    assert totals["d19"] is None            # smudged
    assert docs["d19"]["fields"]["total"]["raw"] == "1O2.8?"


def test_fields_keep_their_source_tokens():
    d = by_id(pipeline.run())["d01"]
    tokens = {t["id"]: t["text"] for t in d["page"]["tokens"]}
    assert d["fields"]["vendor"]["value"] == "Halverson Flour Mill"
    assert tokens[d["fields"]["vendor"]["src"][0]] == "HALVERSON FLOUR MILL"
    assert d["fields"]["reference"]["value"] == "INV-5521"
    assert "465.20" in [tokens[s] for s in d["fields"]["total"]["src"]]


def test_first_run_statuses():
    docs = by_id(pipeline.run())
    posted = {i for i, d in docs.items() if d["status"] == "posted"}
    review = {i for i, d in docs.items() if d["status"] == "review"}
    assert posted == {"d01", "d02", "d05", "d07", "d08", "d09", "d10", "d11", "d14", "d16"}
    assert review == {"d03", "d04", "d06", "d12", "d15", "d17", "d18", "d19"}
    assert docs["d13"]["status"] == "duplicate" and docs["d13"]["dup_of"] == "d02"


def test_canadian_date_is_flagged_both_ways():
    d = by_id(pipeline.run())["d06"]
    assert d["fields"]["date"]["value"] == "2026-12-05"
    assert d["fields"]["date"]["alts"] == ["2026-12-05", "2026-05-12"]
    assert {b["type"] for b in d["blockers"]} == {"date", "fx"}


def test_typo_total_is_caught_and_fixed_from_the_lines():
    d = by_id(pipeline.run())["d12"]
    math = next(b for b in d["blockers"] if b["type"] == "math")
    assert math["fix"]["patch"] == {"total": 127.74}
    assert "127.74" in math["detail"]
    ok, open_, _ = pipeline.decide({}, {}, "d12", "post", {"total": 127.47, "account": "6100"})
    assert not ok and open_[0]["type"] == "math"
    ok, open_, _ = pipeline.decide({}, {}, "d12", "post", {"total": 127.74, "account": "6100"})
    assert ok and open_ == []


def test_smudged_total_uses_lines_and_bank():
    d = by_id(pipeline.run())["d19"]
    assert d["match"]["bank_id"] == "b21" and d["match"]["kind"] == "lines match bank"
    blocker = next(b for b in d["blockers"] if b["type"] == "total")
    assert blocker["fix"]["patch"] == {"total": 102.83}


def test_learned_vendor_rule_posts_the_next_receipt():
    ok, _, learned = pipeline.decide({}, {}, "d03", "post", {"account": "5010", "remember": True})
    assert ok and learned == {"Greenfield Produce": "5010"}
    decisions = {"d03": {"action": "post", "patch": {"account": "5010", "remember": True}}}
    docs = by_id(pipeline.run(decisions, learned))
    assert docs["d03"]["status"] == "posted" and docs["d03"]["posted_by"] == "you"
    assert docs["d17"]["status"] == "posted" and docs["d17"]["posted_by"] == "your rule"


def test_meals_need_a_business_purpose():
    ok, open_, _ = pipeline.decide({}, {}, "d04", "post", {"account": "6600"})
    assert not ok and [b["type"] for b in open_] == ["purpose"]
    ok, _, _ = pipeline.decide({}, {}, "d04", "post", {"account": "6600", "note": "Supplier tasting with Halverson"})
    assert ok


def test_foreign_invoice_books_the_wired_amount():
    d = by_id(pipeline.run())["d06"]
    assert d["match"]["kind"] == "fx" and d["match"]["rate"] == 0.7317
    patch = {"date": "2026-12-05", "usd_total": 672.41}
    ok, _, _ = pipeline.decide({}, {}, "d06", "post", patch)
    assert ok
    state = pipeline.run({"d06": {"action": "post", "patch": patch}})
    green = next(a for a in state["summary"]["by_account"] if a["account"] == "5020")
    assert green["usd"] == 672.41


def test_last_month_receipt_needs_a_choice():
    d = by_id(pipeline.run())["d15"]
    assert "period" in {b["type"] for b in d["blockers"]}
    ok, _, _ = pipeline.decide({}, {}, "d15", "post", {"keep_in_period": True, "account": "6700"})
    assert ok
    docs = by_id(pipeline.run({"d15": {"action": "move", "patch": {}}}))
    assert docs["d15"]["status"] == "moved"


def test_bank_lines_without_receipts():
    state = pipeline.run()
    status = {b["id"]: b["status"] for b in state["bank"]}
    assert [i for i, s in status.items() if s == "missing receipt"] == ["b07", "b16", "b18"]
    assert status["b13"] == status["b23"] == "no receipt needed"
    assert state["summary"]["missing_usd"] == 151.37


def test_ai_numbers_must_be_printed_on_the_page():
    d = by_id(pipeline.run())["d19"]
    ex = {"fields": d["fields"], "items": d["items"], "engine": "rules"}
    merged = merge_ai(ex, {"total": 102.83, "subtotal": 94.99}, d["page"])
    assert merged["fields"]["total"]["value"] is None
    assert "not printed" in merged["ai_notes"][0]
    assert merged["fields"]["subtotal"]["conf"] == 0.99


def test_export_has_posted_entries_and_bank_fees():
    rows = pipeline.export_rows(pipeline.run())
    assert len(rows) == 12
    assert sum(float(r["amount_usd"]) for r in rows) == 2338.34
    assert {r["account"] for r in rows if r["posted_by"] == "bank rule"} == {"6900"}


def test_api_rejects_until_problems_are_fixed(tmp_path, monkeypatch):
    monkeypatch.setenv("TILLROLL_DB", str(tmp_path / "t.db"))
    import importlib

    import app.main as main
    importlib.reload(main)
    client = TestClient(main.app)
    assert client.get("/api/state").status_code == 200
    r = client.post("/api/docs/d12/decision", json={"patch": {"account": "6100"}})
    assert r.status_code == 409 and r.json()["detail"]["blockers"][0]["type"] == "math"
    r = client.post("/api/docs/d12/decision", json={"patch": {"account": "6100", "total": 127.74}})
    assert r.status_code == 200
    assert next(d for d in r.json()["docs"] if d["id"] == "d12")["status"] == "posted"
    assert client.get("/api/export.csv").text.startswith("date,vendor,account")
