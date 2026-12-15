// Talks to the FastAPI backend when VITE_API_URL is set. Without it (the
// GitHub Pages demo) it loads a snapshot made by scripts/export_static.py and
// applies decisions in the browser with the same rules.
import { decideLocally } from "./logic";
import type { Action, Blocker, Patch, State } from "./types";

const API = import.meta.env.VITE_API_URL as string | undefined;
export const DEMO = !API;

export async function loadState(): Promise<State> {
  const res = await fetch(API ? `${API}/api/state` : "./data.json");
  if (!res.ok) throw new Error(`Could not load the books (${res.status})`);
  return res.json();
}

export type DecideResult =
  | { ok: true; state: State; message: string }
  | { ok: false; blockers: Blocker[]; message: string };

export async function decide(state: State, id: string, action: Action, patch: Patch): Promise<DecideResult> {
  if (!API) return { ok: true, ...decideLocally(state, id, action, patch) };
  const res = await fetch(`${API}/api/docs/${id}/decision`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action, patch }),
  });
  const body = await res.json();
  if (res.status === 409) return { ok: false, blockers: body.detail.blockers, message: body.detail.message };
  if (!res.ok) return { ok: false, blockers: [], message: typeof body.detail === "string" ? body.detail : "Not saved" };
  const before = state.docs.filter((d) => d.status === "posted").length;
  const after = (body as State).docs.filter((d) => d.status === "posted").length;
  const label = action === "post" ? `Posted. ${after - before} document${after - before === 1 ? "" : "s"} posted.` : "Saved.";
  return { ok: true, state: body, message: label };
}
