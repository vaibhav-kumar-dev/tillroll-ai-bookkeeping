"""Optional second reader. When ANTHROPIC_API_KEY is set, Claude reads the
OCR text and returns the same fields as the rules extractor.

Guard rail: a number from Claude only counts if it is printed on the page.
If it is not, it is dropped and the reviewer sees why. Claude can confirm or
fill in a value; it can never invent one.
"""
from __future__ import annotations

import copy
import json
import os
import re

from .extract import field, lines_of

MODEL = os.getenv("TILLROLL_MODEL", "claude-sonnet-4-5")
PROMPT = """You read OCR text from a receipt or supplier invoice for a US small business.
Reply with one JSON object and nothing else:
{"vendor": string or null, "date": "YYYY-MM-DD" or null, "reference": string or null,
 "currency": "USD" or another ISO code, "subtotal": number or null, "tax": number or null,
 "tip": number or null, "total": number or null}
Use null when a value is not printed. Do not calculate values that are not printed.

OCR text:
"""
AMOUNTS = ("subtotal", "tax", "tip", "total")


def page_text(page: dict) -> str:
    return "\n".join(" ".join(t["text"] for t in row) for row in lines_of(page))


def claude_reader(page: dict) -> dict | None:
    if not os.getenv("ANTHROPIC_API_KEY"):
        return None
    import anthropic  # pip install anthropic

    client = anthropic.Anthropic()
    msg = client.messages.create(model=MODEL, max_tokens=500,
                                 messages=[{"role": "user", "content": PROMPT + page_text(page)}])
    text = "".join(getattr(b, "text", "") for b in msg.content)
    found = re.search(r"\{.*\}", text, re.S)
    return json.loads(found.group(0)) if found else None


def printed(value: float, text: str) -> bool:
    return f"{value:,.2f}" in text or f"{value:.2f}" in text


def merge_ai(ex: dict, ai: dict | None, page: dict) -> dict:
    if not ai:
        return ex
    text = page_text(page)
    fields = copy.deepcopy(ex["fields"])
    notes = []
    for key in AMOUNTS:
        value = ai.get(key)
        if value is None:
            continue
        value = float(value)
        if not printed(value, text):
            notes.append(f"Claude gave {key} {value:,.2f}, which is not printed on the page. Ignored.")
            continue
        mine = fields[key]["value"]
        if mine is None:
            fields[key] = field(value, 0.9, [], note="Read by Claude")
        elif abs(mine - value) < 0.005:
            fields[key]["conf"] = max(fields[key]["conf"], 0.99)
        else:
            notes.append(f"Claude read {key} as {value:,.2f}, the rules read {mine:,.2f}. Kept the rules value.")
            fields[key]["conf"] = min(fields[key]["conf"], 0.7)
    for key in ("vendor", "date", "reference"):
        value = ai.get(key)
        if value and fields[key]["value"] is None:
            fields[key] = field(value, 0.85, [], note="Read by Claude")
        elif value and str(value).lower() == str(fields[key]["value"]).lower():
            fields[key]["conf"] = max(fields[key]["conf"], 0.99)
    return {"fields": fields, "items": ex["items"], "engine": "rules + Claude", "ai_notes": notes}
