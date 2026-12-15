import { exportCsv, money } from "../logic";
import type { State } from "../types";

type Props = { state: State; asked: Set<string>; onGo: (tab: "review" | "bank") => void };

export default function MonthClose({ state, asked, onGo }: Props) {
  const s = state.summary;
  const needs = s.counts.review + s.counts.duplicate;
  const missing = state.bank.filter((b) => b.status === "missing receipt");
  const unasked = missing.filter((b) => !asked.has(b.id)).length;
  const groups = [...new Set(state.accounts.map((a) => a.group))];
  const steps = [
    { ok: needs === 0, title: "Every document reviewed",
      text: needs ? `${needs} still ${needs === 1 ? "needs" : "need"} you.` : "Nothing left in the pile.", go: "review" as const },
    { ok: missing.length === 0, title: "Every card charge has a receipt",
      text: missing.length
        ? `${missing.length} charges, $${money(s.missing_usd)}, have no receipt.${unasked ? "" : " You asked for all of them."}`
        : "All matched.", go: "bank" as const },
    { ok: true, title: "Nothing posted twice",
      text: s.counts.duplicate + s.counts.discarded
        ? `${s.counts.duplicate + s.counts.discarded} extra ${s.counts.duplicate + s.counts.discarded === 1 ? "copy" : "copies"} caught before posting.`
        : "No extra copies found." },
  ];

  const download = () => {
    const blob = new Blob([exportCsv(state)], { type: "text/csv" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `larkspur-${state.client.period}.csv`;
    a.click();
    URL.revokeObjectURL(a.href);
  };

  return (
    <section className="sheet close">
      <header className="sheet-head">
        <div>
          <h2>Close {state.client.period_label}</h2>
          <p className="muted">What is posted so far, and what stands between you and a closed month.</p>
        </div>
        <button className="post slim" onClick={download}>Download CSV for QuickBooks or Xero</button>
      </header>

      <div className="close-grid">
        <ol className="steps">
          {steps.map((st) => (
            <li key={st.title} className={st.ok ? "ok" : "todo"}>
              <span className="dot" aria-hidden>{st.ok ? "✓" : "!"}</span>
              <div>
                <b>{st.title}</b>
                <p>{st.text}</p>
                {!st.ok && st.go && <button className="link" onClick={() => onGo(st.go)}>Go there</button>}
              </div>
            </li>
          ))}
        </ol>

        <table className="ledger pl">
          <caption>Spending posted in {state.client.period_label}</caption>
          <thead><tr><th>Account</th><th className="num">USD</th></tr></thead>
          {groups.map((g) => {
            const rows = s.by_account.filter((r) => state.accounts.find((a) => a.code === r.account)?.group === g);
            if (!rows.length) return null;
            const sub = rows.reduce((t, r) => t + r.usd, 0);
            return (
              <tbody key={g}>
                <tr className="grp"><th colSpan={2}>{g}</th></tr>
                {rows.map((r) => (
                  <tr key={r.account}><td><span className="code">{r.account}</span> {r.name}</td><td className="num">{money(r.usd)}</td></tr>
                ))}
                <tr className="subtotal"><td>Total {g.toLowerCase()}</td><td className="num">{money(sub)}</td></tr>
              </tbody>
            );
          })}
          <tfoot><tr className="grand"><td>Total posted</td><td className="num">{money(s.total_usd)}</td></tr></tfoot>
        </table>
      </div>
    </section>
  );
}
