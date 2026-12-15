export type Token = { id: string; text: string; x: number; y: number; w: number; h: number; a: "l" | "r" | "c" };
export type Page = { kind: "receipt" | "invoice"; width: number; height: number; tokens: Token[] };

export type Field = {
  value: string | number | null;
  conf: number;
  src: string[];
  raw?: string;
  note?: string;
  alts?: string[];
};

export type Patch = {
  date?: string;
  total?: number;
  usd_total?: number;
  account?: string;
  remember?: boolean;
  note?: string;
  keep_in_period?: boolean;
};

export type Action = "post" | "discard" | "move";
export type Fix = { label: string; patch?: Patch; action?: Action };

export type Blocker = {
  type: "duplicate" | "date" | "total" | "math" | "period" | "fx" | "account" | "purpose";
  title: string;
  detail: string;
  fix?: Fix | null;
  options?: Fix[];
  needs?: string;
};

export type Match = {
  bank_id: string;
  date: string;
  desc: string;
  usd: number;
  kind: "exact" | "fx" | "lines match bank" | "from bank";
  score: number;
  rate?: number;
};

export type Status = "posted" | "review" | "duplicate" | "discarded" | "moved";

export type Doc = {
  id: string;
  file: string;
  via: string;
  kind: "receipt" | "invoice";
  faded: boolean;
  page: Page;
  engine: string;
  fields: Record<"vendor" | "date" | "reference" | "currency" | "subtotal" | "tax" | "tip" | "total" | "payment", Field>;
  items: { desc: string; amount: number; src: string[] }[];
  expected_total: number | null;
  category: { account: string; conf: number; source: string; reason: string };
  status: Status;
  posted_by?: string;
  posting?: { date: string; account: string; account_name: string; usd: number; note: string };
  match: Match | null;
  blockers: Blocker[];
  decision: { action: Action; patch: Patch } | null;
  dup_of?: string;
  dup_file?: string;
};

export type BankLine = {
  id: string;
  date: string;
  desc: string;
  amount: number;
  doc_id: string | null;
  status: "matched" | "missing receipt" | "no receipt needed";
  account?: string;
};

export type Account = { code: string; name: string; group: string };

export type Summary = {
  by_account: { account: string; name: string; usd: number }[];
  total_usd: number;
  counts: Record<string, number>;
  missing_receipts: number;
  missing_usd: number;
};

export type State = {
  client: { name: string; city: string; period: string; period_label: string; today: string; closed_through: string };
  accounts: Account[];
  docs: Doc[];
  bank: BankLine[];
  learned: Record<string, string>;
  summary: Summary;
};
