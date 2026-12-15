import { money, niceDate } from "../logic";
import type { State } from "../types";

type Props = { state: State; asked: Set<string>; onAsk: (id: string) => void; onOpen: (docId: string) => void };

const KIND: Record<string, string> = {
  exact: "Same amount",
  fx: "Converted from CAD",
  "lines match bank": "Matches the item lines",
  "from bank": "By name and date",
};

export default function BankMatch({ state, asked, onAsk, onOpen }: Props) {
  const docs = new Map(state.docs.map((d) => [d.id, d]));
  const matched = state.bank.filter((b) => b.status === "matched").length;
  return (
    <section className="sheet">
      <header className="sheet-head">
        <div>
          <h2>Bank match</h2>
          <p className="muted">
            Business checking and the two company cards for {state.client.period_label}.
            {" "}{matched} of {state.bank.length} lines have a document.
          </p>
        </div>
      </header>
      <div className="table-wrap">
        <table className="ledger">
          <thead>
            <tr><th>Date</th><th>Bank line</th><th className="num">Amount</th><th>Document</th><th>How it matched</th></tr>
          </thead>
          <tbody>
            {state.bank.map((b) => {
              const d = b.doc_id ? docs.get(b.doc_id) : undefined;
              return (
                <tr key={b.id} className={b.status === "missing receipt" ? "missing" : ""}>
                  <td>{niceDate(b.date)}</td>
                  <td className="desc">{b.desc}</td>
                  <td className="num">({money(-b.amount)})</td>
                  <td>
                    {d ? (
                      <button className="link" onClick={() => onOpen(d.id)}>{d.file}</button>
                    ) : b.status === "no receipt needed" ? (
                      <span className="muted">Bank fee, no receipt needed</span>
                    ) : asked.has(b.id) ? (
                      <span className="asked">Asked for the receipt</span>
                    ) : (
                      <span className="red">Missing receipt <button className="link" onClick={() => onAsk(b.id)}>Mark as asked</button></span>
                    )}
                  </td>
                  <td>
                    {d?.match ? <span className="tag">{KIND[d.match.kind]}{d.match.rate ? ` at ${d.match.rate}` : ""}</span> : null}
                    {d && d.status !== "posted" ? <span className="tag warn">Waiting for review</span> : null}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="muted small">Money out is shown in brackets, the way it appears on a ledger.</p>
    </section>
  );
}
