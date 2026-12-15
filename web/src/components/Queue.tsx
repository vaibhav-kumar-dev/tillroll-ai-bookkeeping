import { money } from "../logic";
import type { Doc } from "../types";

type Props = { docs: Doc[]; selected: string; onSelect: (id: string) => void };

function amount(d: Doc) {
  const v = d.posting?.usd ?? (d.fields.total.value as number | null) ?? d.expected_total;
  const cur = d.posting ? "USD" : (d.fields.currency.value as string);
  return v == null ? "?" : `${cur === "USD" ? "$" : cur + " "}${money(v)}`;
}

function line(d: Doc) {
  if (d.status === "posted") {
    const by = d.posted_by === "you" ? "by you" : d.posted_by === "your rule" ? "by your rule" : "on its own";
    return `${d.posting?.account_name}, ${by}`;
  }
  if (d.status === "discarded") return "Extra copy, discarded";
  if (d.status === "moved") return "Sent to last month";
  const first = d.blockers[0]?.title ?? "Ready";
  return d.blockers.length > 1 ? `${first}, and ${d.blockers.length - 1} more` : first;
}

const GROUPS: { title: string; test: (d: Doc) => boolean; tone: string }[] = [
  { title: "Needs you", test: (d) => d.status === "review" || d.status === "duplicate", tone: "g-need" },
  { title: "Posted", test: (d) => d.status === "posted", tone: "g-done" },
  { title: "Set aside", test: (d) => d.status === "discarded" || d.status === "moved", tone: "g-aside" },
];

export default function Queue({ docs, selected, onSelect }: Props) {
  return (
    <nav className="queue" aria-label="Documents">
      {GROUPS.map((g) => {
        const list = docs.filter(g.test);
        if (!list.length) return null;
        return (
          <section key={g.title} className={`q-group ${g.tone}`}>
            <h3>{g.title} <span>{list.length}</span></h3>
            <ul>
              {list.map((d) => (
                <li key={d.id}>
                  <button className={`q-row ${d.id === selected ? "on" : ""}`} onClick={() => onSelect(d.id)}
                          aria-current={d.id === selected ? "true" : undefined}>
                    <span className="q-vendor">{d.fields.vendor.value ?? d.file}</span>
                    <span className="q-amt">{amount(d)}</span>
                    <span className="q-line">{line(d)}</span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        );
      })}
      <p className="q-keys">Press <kbd>J</kbd> and <kbd>K</kbd> to move through the list.</p>
    </nav>
  );
}
