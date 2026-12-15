"""Tillroll API. Run with: uvicorn app.main:app --reload"""
from __future__ import annotations

import csv
import datetime as dt
import io
import os
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field

from . import pipeline, samples
from .checks import expected_total
from .extract import extract
from .llm import claude_reader
from .store import Store

app = FastAPI(title="Tillroll API", version="1.0.0")
app.add_middleware(CORSMiddleware,
                   allow_origins=os.getenv("TILLROLL_ORIGINS", "http://localhost:5173").split(","),
                   allow_methods=["*"], allow_headers=["*"])
store = Store(os.getenv("TILLROLL_DB", "tillroll.db"))
AI = claude_reader if os.getenv("ANTHROPIC_API_KEY") else None
CODES = {a["code"] for a in samples.ACCOUNTS}


class Patch(BaseModel):
    date: dt.date | None = None
    total: float | None = Field(None, ge=0)
    usd_total: float | None = Field(None, ge=0)
    account: str | None = None
    remember: bool = False
    note: str | None = Field(None, max_length=500)
    keep_in_period: bool = False


class Decision(BaseModel):
    action: Literal["post", "discard", "move"] = "post"
    patch: Patch = Patch()


class Page(BaseModel):
    kind: Literal["receipt", "invoice"]
    width: int
    height: int
    tokens: list[dict]


def state() -> dict:
    return pipeline.run(store.decisions(), store.learned(), AI)


@app.get("/api/state")
def get_state():
    return state()


@app.post("/api/docs/{doc_id}/decision")
def post_decision(doc_id: str, body: Decision):
    patch = body.patch.model_dump(exclude_defaults=True)
    if "date" in patch:
        patch["date"] = patch["date"].isoformat()
    if patch.get("account") and patch["account"] not in CODES:
        raise HTTPException(422, "Unknown account code")
    try:
        ok, open_, learned = pipeline.decide(store.decisions(), store.learned(), doc_id, body.action, patch)
    except KeyError:
        raise HTTPException(404, "No document with that id")
    if not ok:
        raise HTTPException(409, {"message": "This document still needs attention", "blockers": open_})
    store.save(doc_id, body.action, patch, learned)
    return state()


@app.post("/api/extract")
def extract_page(page: Page):
    """Read one OCR'd page (tokens with boxes) and return fields with their sources."""
    known = list(pipeline.rules_from(store.learned()))
    result = extract(page.model_dump(), known)
    result["expected_total"] = expected_total(result["fields"], result["items"])
    return result


@app.get("/api/export.csv")
def export_csv():
    rows = pipeline.export_rows(state())
    buf = io.StringIO()
    cols = ["date", "vendor", "account", "account_name", "amount_usd", "currency", "original_amount",
            "reference", "document", "posted_by", "note"]
    writer = csv.DictWriter(buf, fieldnames=cols)
    writer.writeheader()
    writer.writerows(rows)
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="tillroll-2026-12.csv"'})


@app.post("/api/reset")
def reset():
    store.reset()
    return state()
