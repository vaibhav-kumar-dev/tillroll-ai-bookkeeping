import type { CSSProperties, ReactNode } from "react";
import { MEALS, money, niceDate, openBlockers } from "../logic";
import type { Action, Blocker, Doc, Fix, Patch, State } from "../types";
import { FIELD_LABEL, FIELD_ORDER } from "./Paper";
import type { FieldKey } from "./Paper";

type Props = {
  state: State;
  doc: Doc;
  patch: Patch;
  setPatch: (p: Patch) => void;
  onDecide: (action: Action, patch: Patch) => void;
  busy: boolean;
  error: string | null;
  hot: FieldKey | null;
  onHot: (k: FieldKey | null) => void;
};

const UNDO: Record<Blocker["type"], (keyof Patch)[]> = {
  duplicate: [], date: ["date"], total: ["total"], math: ["total"], period: ["keep_in_period"],
  fx: ["usd_total"], account: ["account", "remember"], purpose: ["note"],
};

const MATCH_LABEL: Record<string, string> = {
  exact: "Same amount",
  fx: "Converted",
  "lines match bank": "Bank agrees with the lines",
  "from bank": "Matched by name and date",
};

const BY: Record<string, string> = {
  auto: "on its own, from the vendor's history",
  "your rule": "by the rule you saved this month",
  you: "by you",
};

function show(doc: Doc, key: FieldKey, patch: Patch): { text: string; was?: string } | null {
  const f = doc.fields[key];
  const cur = doc.fields.currency.value === "USD" ? "$" : `${doc.fields.currency.value} `;
  if (key === "date") {
    const v = patch.date ?? (f.value as string | null);
    if (!v) return { text: "Not found" };
    return { text: niceDate(v), was: patch.date && patch.date !== f.value ? niceDate(f.value as string) : undefined };
  }
  if (["subtotal", "tax", "tip", "total"].includes(key)) {
    const v = key === "total" ? patch.total ?? (f.value as number | null) : (f.value as number | null);
    if (v == null) return f.raw ? { text: `Unreadable (${f.raw})` } : key === "total" ? { text: "Not found" } : null;
    const was = key === "total" && patch.total != null && f.value != null && patch.total !== f.value
      ? `${cur}${money(f.value as number)}` : key === "total" && patch.total != null && f.raw ? f.raw : undefined;
    return { text: `${cur}${money(v)}`, was };
  }
  if (f.value == null) return null;
  return { text: String(f.value) };
}

function Card({ b, open, onFix, onUndo, children }: {
  b: Blocker; open: boolean; onFix: (f: Fix) => void; onUndo: () => void; children?: ReactNode;
}) {
  if (!open) {
    return (
      <li className="need done">
        <span className="tick" aria-hidden>✓</span>
        <span><b>{b.title}</b>: sorted.</span>
        {UNDO[b.type].length > 0 && <button className="link" onClick={onUndo}>Undo</button>}
      </li>
    );
  }
  const fixes = [...(b.fix ? [b.fix] : []), ...(b.options ?? [])];
  return (
    <li className={`need ${b.type}`}>
      <b>{b.title}</b>
      <p>{b.detail}</p>
      {children}
      {fixes.length > 0 && (
        <div className="fixes">
          {fixes.map((f, i) => (
            <button key={f.label} className={i === 0 && b.fix ? "fix main" : "fix"} onClick={() => onFix(f)}>{f.label}</button>
          ))}
        </div>
      )}
    </li>
  );
}

export default function Inspector({ state, doc, patch, setPatch, onDecide, busy, error, hot, onHot }: Props) {
  const period = state.client.period;
  const reviewing = doc.status === "review" || doc.status === "duplicate";
  const open = reviewing ? openBlockers(doc, patch, period) : [];
  const types = new Set([...doc.blockers.map((b) => b.type), ...open.map((b) => b.type)]);
  const cards = [...types].map((t) => open.find((b) => b.type === t) ?? doc.blockers.find((b) => b.type === t)!);
  const vendor = String(doc.fields.vendor.value ?? doc.file);
  const account = patch.account ?? doc.posting?.account ?? doc.category.account;
  const newVendor = doc.category.source === "words on document" || doc.category.source === "no match";
  const total = doc.posting?.usd ?? patch.usd_total ?? patch.total ?? (doc.fields.total.value as number | null);
  const usd = doc.posting != null || patch.usd_total != null || doc.fields.currency.value === "USD";

  const fix = (f: Fix) => (f.action ? onDecide(f.action, patch) : setPatch({ ...patch, ...f.patch }));
  const undo = (b: Blocker) => {
    const next = { ...patch };
    for (const k of UNDO[b.type]) delete next[k];
    setPatch(next);
  };
  const groups = [...new Set(state.accounts.map((a) => a.group))];

  return (
    <aside className="inspector" aria-label="What was read">
      <header className="ins-head">
        <div>
          <h2>{vendor}</h2>
          <p className="muted">{doc.file}. {doc.via}.</p>
        </div>
        <div className="ins-total">
          {total == null
            ? <span className="big unread">Total unreadable</span>
            : <span className="big">{`${usd ? "$" : doc.fields.currency.value + " "}${money(total)}`}</span>}
          <span className="muted">{niceDate(doc.posting?.date ?? patch.date ?? (doc.fields.date.value as string))}</span>
        </div>
      </header>

      {doc.status === "posted" && doc.posting && (
        <p className="banner posted">
          Posted to <b>{doc.posting.account_name}</b> {BY[doc.posted_by ?? "auto"]}.
          {doc.posting.note && <> Note: {doc.posting.note}</>}
        </p>
      )}
      {doc.status === "discarded" && <p className="banner aside">Discarded as an extra copy of {doc.dup_file}.</p>}
      {doc.status === "moved" && <p className="banner aside">Sent to last month. It will not count in {state.client.period_label}.</p>}

      {reviewing && (
        <section>
          <h3 className="ins-h">
            {open.length ? `${open.length} ${open.length === 1 ? "thing needs" : "things need"} you` : "Ready to post"}
          </h3>
          <ul className="needs">
            {cards.map((b) => (
              <Card key={b.type} b={b} open={open.some((o) => o.type === b.type)} onFix={fix} onUndo={() => undo(b)}>
                {b.type === "purpose" && (
                  <textarea
                    value={patch.note ?? ""} rows={2} maxLength={500}
                    placeholder="For example: tasting with our flour supplier, Sam and Dana"
                    aria-label="Business purpose and who attended"
                    onChange={(e) => setPatch({ ...patch, note: e.target.value })}
                  />
                )}
              </Card>
            ))}
          </ul>
        </section>
      )}

      <section>
        <h3 className="ins-h">What was read</h3>
        <dl className="fields">
          {FIELD_ORDER.map((key) => {
            const v = show(doc, key, patch);
            if (!v) return null;
            const conf = doc.fields[key].conf;
            return (
              <div key={key} className={`f-row ${hot === key ? "hot" : ""}`} style={{ "--c": `var(--c-${key})` } as CSSProperties}
                   onMouseEnter={() => onHot(key)} onMouseLeave={() => onHot(null)}>
                <dt>{FIELD_LABEL[key]}</dt>
                <dd>
                  {v.was && <s>{v.was}</s>} {v.text}
                  {conf > 0 && <span className={`conf ${conf < 0.9 ? "low" : ""}`} title="How sure the reader is">{Math.round(conf * 100)}%</span>}
                </dd>
              </div>
            );
          })}
        </dl>
        {doc.items.length > 0 && (
          <details className="items">
            <summary>{doc.items.length} line {doc.items.length === 1 ? "item" : "items"}</summary>
            <table>
              <tbody>
                {doc.items.map((it, i) => (
                  <tr key={i}><td>{it.desc}</td><td className="num">{money(it.amount)}</td></tr>
                ))}
              </tbody>
            </table>
          </details>
        )}
      </section>

      <section>
        <h3 className="ins-h">Account</h3>
        <select
          className="acct" value={account} disabled={!reviewing}
          onChange={(e) => setPatch({ ...patch, account: e.target.value, remember: patch.remember ?? newVendor })}
          aria-label="Account"
        >
          {groups.map((g) => (
            <optgroup key={g} label={g}>
              {state.accounts.filter((a) => a.group === g).map((a) => (
                <option key={a.code} value={a.code}>{a.code} {a.name}</option>
              ))}
            </optgroup>
          ))}
        </select>
        <p className="reason">{doc.category.reason}</p>
        {reviewing && newVendor && patch.account && (
          <label className="check">
            <input type="checkbox" checked={!!patch.remember}
                   onChange={(e) => setPatch({ ...patch, remember: e.target.checked })} />
            Next time, post {vendor} to this account on its own
          </label>
        )}
        {reviewing && account !== MEALS && (
          <input className="note" placeholder="Note for your accountant (optional)" value={patch.note ?? ""}
                 maxLength={500} onChange={(e) => setPatch({ ...patch, note: e.target.value })} aria-label="Note" />
        )}
      </section>

      <section>
        <h3 className="ins-h">Bank</h3>
        {doc.match ? (
          <div className="bankline">
            <span>{niceDate(doc.match.date)}</span>
            <span className="desc">{doc.match.desc}</span>
            <span className="num">${money(doc.match.usd)}</span>
            <span className="tag">{MATCH_LABEL[doc.match.kind]}{doc.match.rate ? ` at ${doc.match.rate}` : ""}</span>
          </div>
        ) : (
          <p className="muted">{doc.status === "duplicate" ? "The bank line already belongs to the first copy." : "No bank line found yet."}</p>
        )}
      </section>

      {doc.status === "review" && (
        <footer className="ins-foot">
          {error && <p className="error" role="alert">{error}</p>}
          <button className="post" disabled={busy || open.length > 0} onClick={() => onDecide("post", patch)}>
            {open.length ? `Sort ${open.length} ${open.length === 1 ? "thing" : "things"} first` : "Post to the books"}
          </button>
        </footer>
      )}
    </aside>
  );
}
