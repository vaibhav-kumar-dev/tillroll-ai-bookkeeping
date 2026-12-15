# Tillroll

AI bookkeeping for receipts and supplier invoices. It reads each document, shows exactly where every number came from, checks the math, matches the bank and gets the month ready to close. Anything it is not sure about waits for a person, with the reason in plain words and a one-click fix.

**Live demo:** https://vaibhav-kumar-dev.github.io/tillroll-ai-bookkeeping/

> Demo with made-up data. Larkspur Coffee Roasters, every vendor and every number here are invented. Web addresses use the reserved `.example` ending.

![Review screen](screenshots/review.png)

## What it does

- Reads vendor, date, invoice number, subtotal, tax, tip, total and the card used, and keeps where each value sits on the page. Hover a value to see it on the document.
- Posts a document on its own only when every check passes and the vendor has a history. Everything else waits for review.
- Checks the math. A receipt that says 127.47 when its lines add up to 127.74 is caught, and the card charge settles it.
- Works out a smudged total from the lines and the bank instead of guessing.
- Flags dates that can be read two ways, such as 05/12/2026 from a Canadian supplier.
- Books a foreign invoice at the amount that actually left the bank, with the rate.
- Catches the same invoice forwarded twice.
- Learns: pick the account for a new vendor once, and its next receipts post on their own.
- Holds meals until someone adds who attended and why.
- Matches every bank line to a document and lists card charges that have no receipt.
- Month close: a checklist, spending by account, and a CSV with columns you can map when importing into QuickBooks Online or Xero.

![A smudged total worked out from the lines and the bank](screenshots/smudged-total.png)

## How a document moves through

1. OCR text with word positions comes in. Use Tesseract, AWS Textract or Google Document AI. The demo ships documents that are already read.
2. `app/extract.py` reads the fields and keeps the tokens each one came from.
3. Optional: Claude reads the same text (`app/llm.py`). Any number it returns must be printed on the page, or it is dropped with a note.
4. `app/categorize.py` picks the account: your vendor rules first, then words on the document.
5. `app/reconcile.py` finds the bank line: same amount, a converted amount, or the line total when the printed total is wrong.
6. `app/checks.py` lists what stops the document from posting, each with a reason and a fix.
7. The reviewer's choice is checked again on the server before it is saved. A choice that leaves a problem open is refused.

![Foreign invoice with a date that reads two ways](screenshots/foreign-invoice.png)

## Stack

- **Backend:** Python 3.11+, FastAPI, SQLite, pytest
- **Frontend:** React 19, TypeScript and Vite, in `web/`
- **AI (optional):** Claude through the Anthropic API

## Run it

```bash
pip install -r requirements.txt
pytest                              # 14 tests
uvicorn app.main:app --reload       # API on http://localhost:8000

cd web
npm install
VITE_API_URL=http://localhost:8000 npm run dev
```

To let Claude double-check each document, run `pip install anthropic` and set `ANTHROPIC_API_KEY`.

Without `VITE_API_URL` the app runs on a snapshot in the browser, which is what the GitHub Pages demo does. `python scripts/export_static.py` refreshes the snapshot and `npm run build` writes the site to `docs/`.

## API

| Method | Path | Use |
| --- | --- | --- |
| GET | `/api/state` | Documents, fields with their sources, checks, bank match and totals |
| POST | `/api/docs/{id}/decision` | Post, discard or move a document. Refused with 409 while something still blocks it |
| POST | `/api/extract` | Read one OCR'd page and return the fields with their sources |
| GET | `/api/export.csv` | Posted entries for the month |
| POST | `/api/reset` | Clear all decisions (demo) |

![Bank match](screenshots/bank-match.png)

![Month close](screenshots/month-close.png)

Built by Vaibhav Kumar.
