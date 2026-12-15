import { useCallback, useEffect, useMemo, useState } from "react";
import { DEMO, decide, loadState } from "./api";
import BankMatch from "./components/BankMatch";
import Inspector from "./components/Inspector";
import MonthClose from "./components/MonthClose";
import Paper from "./components/Paper";
import type { FieldKey } from "./components/Paper";
import Queue from "./components/Queue";
import type { Action, Doc, Patch, State } from "./types";

type Tab = "review" | "bank" | "close";
const order = (d: Doc) => (d.status === "review" || d.status === "duplicate" ? 0 : d.status === "posted" ? 1 : 2);

function readHash(): { tab: Tab; doc?: string } {
  const [tab, doc] = window.location.hash.replace("#", "").split("/");
  return { tab: tab === "bank" || tab === "close" ? tab : "review", doc };
}

function Roll() {
  return (
    <svg viewBox="0 0 26 30" width="22" height="26" aria-hidden>
      <path d="M3 2h20v24l-2.5-2-2.5 2-2.5-2-2.5 2-2.5-2-2.5 2L3 26z" fill="#fff" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" />
      <path d="M7 8h12M7 12h8M7 16h12" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

export default function App() {
  const [state, setState] = useState<State | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>(() => readHash().tab);
  const [sel, setSel] = useState<string>(() => readHash().doc ?? "");
  const [drafts, setDrafts] = useState<Record<string, Patch>>({});
  const [hot, setHot] = useState<FieldKey | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [decideError, setDecideError] = useState<string | null>(null);
  const [asked, setAsked] = useState<Set<string>>(new Set());

  useEffect(() => {
    loadState()
      .then((s) => {
        setState(s);
        setSel((cur) => (cur && s.docs.some((d) => d.id === cur) ? cur
          : [...s.docs].sort((a, b) => order(a) - order(b))[0].id));
      })
      .catch((e: Error) => setLoadError(e.message));
  }, []);

  useEffect(() => {
    window.history.replaceState(null, "", `#${tab}${tab === "review" && sel ? `/${sel}` : ""}`);
  }, [tab, sel]);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 6000);
    return () => clearTimeout(t);
  }, [toast]);

  const sorted = useMemo(() => (state ? [...state.docs].sort((a, b) => order(a) - order(b)) : []), [state]);
  const doc = sorted.find((d) => d.id === sel) ?? sorted[0];

  const go = useCallback((step: number) => {
    const i = sorted.findIndex((d) => d.id === doc?.id);
    const next = sorted[Math.min(sorted.length - 1, Math.max(0, i + step))];
    if (next) { setSel(next.id); setDecideError(null); }
  }, [sorted, doc]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement;
      if (tab !== "review" || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName) || e.metaKey || e.ctrlKey) return;
      if (e.key === "j") go(1);
      if (e.key === "k") go(-1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [go, tab]);

  if (loadError) return <p className="fatal">{loadError}</p>;
  if (!state || !doc) return <p className="fatal">Opening the books…</p>;

  const patch = drafts[doc.id] ?? {};
  const setPatch = (p: Patch) => { setDrafts({ ...drafts, [doc.id]: p }); setDecideError(null); };

  const onDecide = async (action: Action, p: Patch) => {
    setBusy(true);
    const res = await decide(state, doc.id, action, p);
    setBusy(false);
    if (!res.ok) { setDecideError(res.message); return; }
    setState(res.state);
    setToast(res.message);
    const rest = { ...drafts };
    delete rest[doc.id];
    setDrafts(rest);
    const nextNeed = [...res.state.docs].find((d) => (d.status === "review" || d.status === "duplicate") && d.id !== doc.id);
    if (nextNeed) setSel(nextNeed.id);
  };

  const c = state.summary.counts;
  const needs = c.review + c.duplicate;
  const total = state.docs.length - c.discarded - c.moved;

  return (
    <div className="app">
      <header className="top">
        <div className="brand"><Roll /><span>Tillroll</span></div>
        <div className="client">
          <b>{state.client.name}</b>
          <span>{state.client.period_label} books</span>
        </div>
        <nav className="tabs" aria-label="Sections">
          <button className={tab === "review" ? "on" : ""} onClick={() => setTab("review")}>
            Review {needs > 0 && <span className="count red">{needs}</span>}
          </button>
          <button className={tab === "bank" ? "on" : ""} onClick={() => setTab("bank")}>
            Bank match {state.summary.missing_receipts > 0 && <span className="count">{state.summary.missing_receipts}</span>}
          </button>
          <button className={tab === "close" ? "on" : ""} onClick={() => setTab("close")}>Close the month</button>
        </nav>
        <div className="progress" title="Documents posted this month">
          <span>{c.posted} of {total} posted</span>
          <span className="bar"><span style={{ width: `${(100 * c.posted) / Math.max(1, total)}%` }} /></span>
        </div>
      </header>
      {DEMO && (
        <p className="demo-bar">
          Demo with made-up receipts and invoices for a made-up coffee roaster. Your choices stay in this browser tab.
        </p>
      )}

      {tab === "review" && (
        <main className="review">
          <Queue docs={sorted} selected={doc.id} onSelect={(id) => { setSel(id); setDecideError(null); }} />
          <section className="desk" aria-label="Document">
            <div className="desk-bar">
              <span>{doc.kind === "receipt" ? "Receipt photo" : "Invoice PDF"}, read by {doc.engine}</span>
              <span>Hover a value to see where it came from</span>
            </div>
            <Paper doc={doc} hot={hot} onHot={setHot} />
          </section>
          <Inspector state={state} doc={doc} patch={patch} setPatch={setPatch} onDecide={onDecide}
                     busy={busy} error={decideError} hot={hot} onHot={setHot} />
        </main>
      )}
      {tab === "bank" && (
        <BankMatch state={state} asked={asked} onAsk={(id) => setAsked(new Set(asked).add(id))}
                   onOpen={(id) => { setSel(id); setTab("review"); }} />
      )}
      {tab === "close" && <MonthClose state={state} asked={asked} onGo={setTab} />}

      {toast && <div className="toast" role="status">{toast}</div>}
    </div>
  );
}
