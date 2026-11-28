import type { ReactNode } from "react";

/** Building blocks of a printed document's body (see `PrintDocument`). */

export function InfoBoxes({ children }: { children: ReactNode }) {
  return <div className="print-boxes">{children}</div>;
}

/** A labelled box of lines; empty lines are dropped, so a missing phone never prints as a blank. */
export function InfoBox({ label, lines }: { label: string; lines: (ReactNode | null | undefined)[] }) {
  return (
    <div className="print-box">
      <div className="print-box-label">{label}</div>
      {lines
        .filter((l) => l !== null && l !== undefined && l !== "" && l !== false)
        .map((l, i) => (
          <div className={i === 0 ? "print-box-line print-strong" : "print-box-line"} key={i}>
            {l}
          </div>
        ))}
    </div>
  );
}

export function PrintTable({
  head,
  rows,
}: {
  head: { label: string; align?: "right" }[];
  rows: ReactNode[][];
}) {
  return (
    <table className="print-table">
      <thead>
        <tr>
          {head.map((h) => (
            <th key={h.label} className={h.align === "right" ? "print-right" : undefined}>
              {h.label}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row, r) => (
          <tr key={r}>
            {row.map((cell, c) => (
              <td key={c} className={head[c]?.align === "right" ? "print-right" : undefined}>
                {cell}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export type TotalRow = { label: string; value: string; strong?: boolean; bar?: boolean };

/** Right-aligned totals; a `bar` row is the charcoal band that carries the main amount. */
export function Totals({ rows }: { rows: TotalRow[] }) {
  return (
    <div className="print-totals">
      {rows.map((r) => (
        <div
          key={r.label}
          className={["print-total", r.bar ? "print-total-bar" : "", r.strong ? "print-strong" : ""].join(" ").trim()}
        >
          <span>{r.label}</span>
          <span>{r.value}</span>
        </div>
      ))}
    </div>
  );
}

export function Signatures({ labels }: { labels: [string, string] }) {
  return (
    <div className="print-signs">
      {labels.map((l) => (
        <div className="print-sign" key={l}>
          {l}
        </div>
      ))}
    </div>
  );
}

/** A heading inside the body, e.g. "Livraisons". */
export function PrintSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="print-section">
      <div className="print-box-label">{title}</div>
      {children}
    </div>
  );
}

/** "Label value" for an `InfoBox` line, or null when there is no value (so the line is dropped). */
export function labelled(label: string, value: string | null | undefined): ReactNode | null {
  if (!value) return null;
  return (
    <>
      <span className="print-muted">{label} </span>
      <span>{value}</span>
    </>
  );
}
