// The same rules as app/checks.py and app/pipeline.py, so the GitHub Pages
// demo behaves like the API: a document posts only when nothing blocks it.
import type { Action, Blocker, Doc, Patch, State } from "./types";

export const MEALS = "6600";

export const money = (v: number | null | undefined) =>
  v == null ? "-" : v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export const niceDate = (iso: string | null | undefined) => {
  if (!iso) return "-";
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString("en-US", {
    month: "short", day: "numeric", year: "numeric", timeZone: "UTC",
  });
};

const near = (a: number, b: number) => Math.abs(a - b) < 0.005;

export function openBlockers(doc: Doc, patch: Patch, period: string): Blocker[] {
  const account = patch.account ?? doc.category.account;
  const note = (patch.note ?? "").trim();
  const date = patch.date ?? (doc.fields.date.value as string | null);
  const out = doc.blockers.filter((b) => {
    switch (b.type) {
      case "duplicate": return true;
      case "date": return !patch.date;
      case "total":
        return patch.total == null || (doc.expected_total != null && !near(patch.total, doc.expected_total));
      case "math": return patch.total == null || !near(patch.total, doc.expected_total ?? patch.total);
      case "period": return !patch.keep_in_period && !!date && date.slice(0, 7) < period;
      case "fx": return patch.usd_total == null;
      case "account": return !patch.account;
      case "purpose": return account === MEALS && !note;
      default: return true;
    }
  });
  // A new answer can raise a problem the document did not have before.
  if (date && date.slice(0, 7) < period && !patch.keep_in_period && !out.some((b) => b.type === "period")) {
    out.push({
      type: "period", title: "Dated before this month",
      detail: `Dated ${niceDate(date)}, and that month is already closed.`,
      options: [{ label: "Post in this month", patch: { keep_in_period: true } },
                { label: "Send to last month", action: "move" }],
    });
  }
  if (account === MEALS && !note && !out.some((b) => b.type === "purpose")) {
    out.push({ type: "purpose", title: "Add who and why",
      detail: "Meals are 50% deductible only with a business purpose and who attended.", needs: "note" });
  }
  return out;
}

function posting(state: State, doc: Doc, patch: Patch) {
  const account = patch.account ?? doc.category.account;
  const total = patch.total ?? (doc.fields.total.value as number | null);
  const usd = patch.usd_total ?? (doc.fields.currency.value === "USD" ? total : null) ?? 0;
  return {
    date: patch.date ?? (doc.fields.date.value as string),
    account,
    account_name: state.accounts.find((a) => a.code === account)?.name ?? account,
    usd,
    note: (patch.note ?? "").trim(),
  };
}

export function summarize(state: State): State["summary"] {
  const byAccount = new Map<string, number>();
  const add = (code: string, v: number) => byAccount.set(code, Math.round(((byAccount.get(code) ?? 0) + v) * 100) / 100);
  for (const d of state.docs) if (d.status === "posted" && d.posting) add(d.posting.account, d.posting.usd);
  for (const b of state.bank) if (b.status === "no receipt needed" && b.account) add(b.account, -b.amount);
  const counts: Record<string, number> = {};
  for (const s of ["posted", "review", "duplicate", "discarded", "moved"]) counts[s] = state.docs.filter((d) => d.status === s).length;
  counts.auto = state.docs.filter((d) => d.posted_by === "auto" || d.posted_by === "your rule").length;
  const missing = state.bank.filter((b) => b.status === "missing receipt");
  const rows = [...byAccount.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([account, usd]) => ({
    account, usd, name: state.accounts.find((a) => a.code === account)?.name ?? account,
  }));
  return {
    by_account: rows,
    total_usd: Math.round(rows.reduce((s, r) => s + r.usd, 0) * 100) / 100,
    counts,
    missing_receipts: missing.length,
    missing_usd: Math.round(-missing.reduce((s, b) => s + b.amount, 0) * 100) / 100,
  };
}

/** Applies a reviewer decision in the browser. Returns the new state and a one-line message. */
export function decideLocally(state: State, id: string, action: Action, patch: Patch): { state: State; message: string } {
  const next: State = structuredClone(state);
  const doc = next.docs.find((d) => d.id === id)!;
  const vendor = doc.fields.vendor.value as string;
  let message = "";
  if (action === "discard") {
    doc.status = "discarded"; doc.blockers = []; doc.decision = { action, patch };
    message = `Discarded the extra copy of ${vendor} ${doc.fields.reference.value ?? ""}.`.replace(" .", ".");
  } else if (action === "move") {
    doc.status = "moved"; doc.blockers = []; doc.decision = { action, patch };
    message = `Sent the ${vendor} receipt to last month's pile.`;
  } else {
    doc.status = "posted"; doc.posted_by = "you"; doc.blockers = []; doc.decision = { action, patch };
    doc.posting = posting(next, doc, patch);
    message = `Posted ${vendor}, $${money(doc.posting.usd)} to ${doc.posting.account_name}.`;
    if (patch.remember && patch.account) {
      next.learned[vendor] = patch.account;
      const name = doc.posting.account_name;
      let more = 0;
      for (const other of next.docs) {
        if (other.id === id || other.status !== "review" || other.fields.vendor.value !== vendor) continue;
        other.category = { account: patch.account, conf: 0.95, source: "your rule", reason: `You chose ${name} for ${vendor} this month.` };
        other.blockers = other.blockers.filter((b) => b.type !== "account");
        if (other.blockers.length === 0) {
          other.status = "posted"; other.posted_by = "your rule";
          other.posting = posting(next, other, {});
          more += 1;
        }
      }
      message += ` Saved the rule ${vendor} goes to ${name}.`;
      if (more) message += ` ${more} more from ${vendor} posted with it.`;
    }
  }
  next.summary = summarize(next);
  return { state: next, message };
}

export function exportCsv(state: State): string {
  const cols = ["date", "vendor", "account", "account_name", "amount_usd", "currency", "original_amount",
    "reference", "document", "posted_by", "note"];
  const rows: Record<string, string>[] = [];
  for (const d of state.docs) {
    if (d.status !== "posted" || !d.posting) continue;
    rows.push({
      date: d.posting.date, vendor: String(d.fields.vendor.value), account: d.posting.account,
      account_name: d.posting.account_name, amount_usd: d.posting.usd.toFixed(2),
      currency: String(d.fields.currency.value),
      original_amount: Number(d.fields.total.value ?? d.posting.usd).toFixed(2),
      reference: String(d.fields.reference.value ?? ""), document: d.file, posted_by: d.posted_by ?? "",
      note: d.posting.note,
    });
  }
  for (const b of state.bank) {
    if (b.status !== "no receipt needed" || !b.account) continue;
    rows.push({
      date: b.date, vendor: b.desc, account: b.account,
      account_name: state.accounts.find((a) => a.code === b.account)?.name ?? "",
      amount_usd: (-b.amount).toFixed(2), currency: "USD", original_amount: (-b.amount).toFixed(2),
      reference: b.id, document: "", posted_by: "bank rule", note: "No receipt needed",
    });
  }
  rows.sort((a, b) => (a.date + a.vendor).localeCompare(b.date + b.vendor));
  const esc = (v: string) => (/[",\n]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v);
  return [cols.join(","), ...rows.map((r) => cols.map((c) => esc(r[c] ?? "")).join(","))].join("\n") + "\n";
}
