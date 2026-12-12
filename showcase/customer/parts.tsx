import { type ReactNode } from "react";
import { ArrowUpRight, CheckCircle2, Info, Inbox } from "lucide-react";
export function Segments({
  label,
  values,
  value,
  set,
}: {
  label: string;
  values: string[];
  value: string;
  set: (v: string) => void;
}) {
  return (
    <div role="group" aria-label={label} className="segments">
      {values.map((v) => (
        <button
          type="button"
          aria-pressed={v === value}
          key={v}
          onClick={() => set(v)}
        >
          {v}
        </button>
      ))}
    </div>
  );
}
export function Hint({ text }: { text: string }) {
  return (
    <span className="hint" tabIndex={0} role="img" aria-label={text}>
      <Info size={15} />
      <span role="tooltip">{text}</span>
    </span>
  );
}
export function Blank({
  title,
  children,
  href,
  link,
}: {
  title: string;
  children: ReactNode;
  href?: string;
  link?: string;
}) {
  return (
    <div className="empty">
      <Inbox size={24} />
      <h3>{title}</h3>
      <p>{children}</p>
      {href && (
        <a href={href}>
          {link} <ArrowUpRight size={14} />
        </a>
      )}
    </div>
  );
}
export function State({ value, tone = "" }: { value: string; tone?: string }) {
  return (
    <span className={"badge " + tone}>
      {tone === "ALLOW" ? <CheckCircle2 size={13} /> : <i />}
      {value}
    </span>
  );
}
export function Facts({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="facts">
      {rows.map(([key, value]) => (
        <div key={key}>
          <dt>{key}</dt>
          <dd>{value ?? "—"}</dd>
        </div>
      ))}
    </dl>
  );
}
