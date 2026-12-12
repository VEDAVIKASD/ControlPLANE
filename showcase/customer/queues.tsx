import { useState } from "react";
import { ShieldCheck, Inbox, ChevronRight, Search } from "lucide-react";
import { Activity, pending, time } from "./data";
import { Blank, State } from "./parts";
export function Queue({
  rows,
  review,
  open,
}: {
  rows: Activity[];
  review: boolean;
  open: (id: string) => void;
}) {
  return (
    <div className="stack">
      {!rows.length ? (
        <Blank
          title={review ? "No cases in this queue" : "No matching receipts"}
        >
          {review
            ? "Escalated requests appear here for a permanent judgment."
            : "Search by exact request ID or adjust the period."}
        </Blank>
      ) : (
        rows.map((r) => (
          <button
            className="menu-line"
            key={r.request_id}
            onClick={() => open(r.request_id)}
          >
            <span className="stack">
              <span className="inline">
                {review ? <Inbox size={16} /> : <ShieldCheck size={16} />}
                <span className="mono">{r.request_id}</span>
                <State
                  value={
                    review
                      ? pending(r)
                        ? "Pending"
                        : r.review
                          ? "Agreed"
                          : "Disagreed"
                      : r.decision
                  }
                  tone={review && !pending(r) ? "MODIFY" : r.decision}
                />
              </span>
              <span className="description">
                {time(r.created_at)} · {r.policy} ·{" "}
                {review
                  ? r.risks.join(", ") || "Inspect findings for rationale"
                  : "Verify signature and chain on open"}
              </span>
            </span>
            <ChevronRight size={16} />
          </button>
        ))
      )}
    </div>
  );
}
export function Searchbar({
  value,
  change,
}: {
  value: string;
  change: (v: string) => void;
}) {
  return (
    <div className="search">
      <Search size={16} />
      <input
        aria-label="Request ID"
        placeholder="Search request ID"
        type="search"
        value={value}
        onChange={(e) => change(e.target.value)}
      />
    </div>
  );
}
