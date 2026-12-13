import { useEffect, useState } from "react";
import { Panel, CopyValue } from "./ui";
import { Segments, Facts, State } from "./parts";
function Highlight({ code }: { code: string }) {
  return (
    <pre>
      {code
        .split(
          /("[^"]*"|'[^']*'|\b(?:curl|import|await|const|fetch|if|throw|new|print|requests|true|false|null|[0-9]+)\b)/g,
        )
        .map((token, i) => (
          <span
            key={i}
            className={i % 2 === 0 ? "" : /^["']/.test(token) ? "str" : "kw"}
          >
            {token}
          </span>
        ))}
    </pre>
  );
}
export function Reference() {
  const [origin, U] = useState("");
  useEffect(() => U(location.origin), []);
  const url = origin + "/v1/chat/completions",
    body = JSON.stringify({
      messages: [{ role: "user", content: "Summarize refund rules." }],
      max_tokens: 128,
    });
  const [language, L] = useState("cURL");
  const examples: Record<string, string> = {
    cURL:
      'curl "' +
      url +
      '" -H "Authorization: Bearer $CONTROLPLANE_API_KEY" -H "Content-Type: application/json" -d \'' +
      body +
      "'",
    Python:
      'import os, requests\nr = requests.post("' +
      url +
      '", headers={"Authorization": "Bearer " + os.environ["CONTROLPLANE_API_KEY"]}, json=' +
      body +
      ', timeout=50)\nr.raise_for_status()\nprint(r.json()["controlplane"]["decision"])',
    JavaScript:
      'const r = await fetch("' +
      url +
      '", {method:"POST", headers:{"Authorization":"Bearer "+process.env.CONTROLPLANE_API_KEY,"Content-Type":"application/json"},body:JSON.stringify(' +
      body +
      ")});\nif (!r.ok) throw Error(String(r.status));\nconsole.log((await r.json()).controlplane.decision);",
  };
  const paths = [
    "/api/events?limit=50&offset=0",
    "/api/events/{request_id}",
    "/api/events/{request_id}/verification",
    "/api/receipt-public-key",
  ];
  return (
    <>
      <div className="toolbar">
        {["Gateway", "Receipts", "Errors"].map((t) => (
          <a key={t} className="endpoint" href={"#" + t}>
            {t}
          </a>
        ))}
      </div>
      <div className="split doc" id="Gateway">
        <Panel title="Governed chat">
          <div className="inline">
            <State value="POST" tone="ALLOW" />
            <b className="mono">/v1/chat/completions</b>
          </div>
          <code>{origin}</code>
          <p>
            Send a scoped inference key in the Authorization header as Bearer
            &lt;key&gt;. Keep it server-side. A conflicting
            X-ControlPlane-Tenant is rejected.
          </p>
          <h3>Request schema</h3>
          <Facts
            rows={[
              ["messages", "Required · array of role and content objects"],
              ["max_tokens", "Integer · capped by provider"],
              ["stream / n", "Only false / 1 supported"],
            ]}
          />
          <h3>Response schema</h3>
          <Facts
            rows={[
              ["choices[0].message.content", "Governed output"],
              ["usage.total_tokens", "Reported inference tokens"],
              ["controlplane", "Request ID, decision, model and timing"],
              [
                "controlplane.governance",
                "Optional findings, calls and tokens",
              ],
            ]}
          />
        </Panel>
        <Panel title="Server example">
          <div className="row">
            <Segments
              label="Language"
              values={Object.keys(examples)}
              value={language}
              set={L}
            />
            <CopyValue value={examples[language]} />
          </div>
          <Highlight code={examples[language]} />
          <p className="notice">
            Running this code uses provider quota. Set CONTROLPLANE_API_KEY in
            your server environment.
          </p>
          <p>
            ALLOW permits a result. MODIFY applies remediation. BLOCK stops it.
            ESCALATE requests human review. ERROR indicates failure. Never
            automatically release withheld content.
          </p>
        </Panel>
      </div>
      <div className="grid2">
        <div className="doc" id="Receipts">
          <Panel title="Event and receipt endpoints">
            {paths.map((path, i) => (
              <div key={path} className="inline">
                <State value="GET" tone="MODIFY" />
                <span className="mono">{path}</span>
                <p>{i === 3 ? "Public" : "audit:read"}</p>
              </div>
            ))}
            <p>
              Check persisted, chain and the optional signed_receipt. Verify
              exact payload bytes against a trusted key, then compare signed
              claims to the request.
            </p>
          </Panel>
        </div>
        <div className="doc" id="Errors">
          <Panel title="Error responses">
            <Facts
              rows={[
                ["400 / 422", "Check the request schema"],
                ["401", "Check credentials and scope"],
                ["403", "Confirm workspace permissions"],
                ["404", "Resource unavailable"],
                ["409", "Duplicate request or conflict"],
                ["429", "Request limit reached"],
                ["502–504", "Provider or service unavailable"],
              ]}
            />
            <p>Check the ledger before retrying an ambiguous failure.</p>
          </Panel>
        </div>
      </div>
    </>
  );
}
