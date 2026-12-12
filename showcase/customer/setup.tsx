import Link from "next/link";
import { ArrowRight, CheckCircle2, Circle, ArrowUpRight } from "lucide-react";
import type { Settings, Config } from "./data";
export function Setup({
  config: c,
  hasRequests,
}: {
  config: Settings & Config;
  hasRequests: boolean;
}) {
  const steps = [
    ["Activate account", "settings", true],
    ["Configure provider", "integrations", c.credential_configured],
    ["Create inference key", "api-keys", c.active_key],
    ["Review policy", "policies", c.policy_seen],
    ["First request", "playground", hasRequests],
    ["Inspect receipt", "receipts", c.receipt_seen],
  ] as const;
  const complete = steps.filter((x) => x[2]).length,
    next = steps.find((x) => !x[2]);
  if (!next)
    return (
      <details className="box">
        <summary>Workspace setup complete · 6 of 6</summary>Provider credentials
        are stored. Connectivity is checked only by a live request.
      </details>
    );
  return (
    <section className="box setup">
      <div className="stack">
        <div className="row">
          <h2>Workspace setup</h2>
          <b>{complete} of 6</b>
        </div>
        <div className="track">
          <div style={{ width: (complete / 6) * 100 + "%" }} />
        </div>
        <p>
          {c.credential_configured
            ? "Gemini key stored. Connectivity is unverified."
            : "An owner or admin can add your workspace’s Gemini key."}
        </p>
        <Link href={"/console/" + next[1]}>
          {next[0]} <ArrowRight size={15} />
        </Link>
      </div>
      <div className="grid2">
        {steps.map(([name, path, done]) => (
          <Link
            key={path}
            aria-label={name + (done ? " complete" : " pending")}
            className="row step"
            href={"/console/" + path}
          >
            {done ? (
              <CheckCircle2 className="done" size={17} />
            ) : (
              <Circle size={16} />
            )}
            {name}
            <ArrowUpRight size={14} />
          </Link>
        ))}
      </div>
    </section>
  );
}
