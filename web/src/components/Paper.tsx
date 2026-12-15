import { useEffect, useRef, useState } from "react";
import type { CSSProperties } from "react";
import type { Doc } from "../types";

export const FIELD_ORDER = ["vendor", "date", "reference", "subtotal", "tax", "tip", "total", "payment"] as const;
export type FieldKey = (typeof FIELD_ORDER)[number];
export const FIELD_LABEL: Record<FieldKey, string> = {
  vendor: "Vendor", date: "Date", reference: "Invoice or receipt no.", subtotal: "Subtotal",
  tax: "Tax", tip: "Tip", total: "Total", payment: "Paid with",
};

function zigzag(w: number, h: number) {
  const tooth = 9, depth = 6, n = Math.ceil(w / tooth);
  const top = Array.from({ length: n + 1 }, (_, i) => `${Math.min(i * tooth, w)}px ${i % 2 ? 0 : depth}px`);
  const bottom = Array.from({ length: n + 1 }, (_, i) => `${Math.max(w - i * tooth, 0)}px ${h - (i % 2 ? 0 : depth)}px`);
  return `polygon(${[...top, ...bottom].join(",")})`;
}

type Props = { doc: Doc; hot: FieldKey | null; onHot: (k: FieldKey | null) => void };

export default function Paper({ doc, hot, onHot }: Props) {
  const wrap = useRef<HTMLDivElement>(null);
  const [room, setRoom] = useState(600);
  useEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setRoom(e.contentRect.width));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const page = doc.page;
  const cap = page.kind === "receipt" ? 1.32 : 1;
  const scale = Math.max(0.3, Math.min(cap, (room - 8) / page.width));
  const owner = new Map<string, FieldKey>();
  for (const key of [...FIELD_ORDER].reverse()) for (const id of doc.fields[key].src) owner.set(id, key);

  return (
    <div className="desk-fit" ref={wrap}>
      <div className="paper-frame" style={{ width: page.width * scale, height: page.height * scale }}>
        <div
          className={`paper ${page.kind} ${doc.faded ? "faded" : ""} ${hot ? "has-hot" : ""}`}
          style={{ width: page.width, height: page.height, transform: `scale(${scale})`,
                   clipPath: page.kind === "receipt" ? zigzag(page.width, page.height) : undefined }}
          aria-label={`Scanned ${page.kind} ${doc.file}`}
        >
          {page.tokens.map((t) => {
            const key = owner.get(t.id);
            const pos: CSSProperties =
              t.a === "r" ? { right: page.width - (t.x + t.w) } :
              t.a === "c" ? { left: "50%", transform: "translateX(-50%)" } : { left: t.x };
            const style = { ...pos, top: t.y, fontSize: t.h, ...(key ? { "--c": `var(--c-${key})` } : {}) } as CSSProperties;
            return (
              <span
                key={t.id}
                className={`tok ${key ? "mark" : ""} ${key && key === hot ? "hot" : ""}`}
                style={style}
                onMouseEnter={key ? () => onHot(key) : undefined}
                onMouseLeave={key ? () => onHot(null) : undefined}
              >
                {t.text}
              </span>
            );
          })}
        </div>
      </div>
    </div>
  );
}
