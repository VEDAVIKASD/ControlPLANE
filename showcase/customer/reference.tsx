import { useEffect, useState } from "react";
import { Panel, CopyValue } from "./ui";
export function Reference() {
  const [origin, U] = useState("");
  useEffect(() => U(location.origin), []);
  const url = origin + "/v1/chat/completions",
    body = JSON.stringify({
      messages: [{ role: "user", content: "Summarize refund rules." }],
      max_tokens: 128,
    });
  return (
    <>
      <Panel title="Gateway API">
        <code>{origin}</code>
        <p>
          POST /v1/chat/completions · Authorization: Bearer &lt;inference
          key&gt;. The key fixes the workspace. A conflicting
          X-ControlPlane-Tenant is rejected. Store credentials on your server.
        </p>
        <p>
          Send JSON with a nonempty messages array of role and content objects.
          Use one non-streaming completion. Output limits are capped by the
          provider. Required scrutiny may withhold a response.
        </p>
        <p>
          Read choices[0].message.content, usage.total_tokens and controlplane.
          The latter includes request_id, decision, model_used, provider_ms and
          optional governance with findings, calls and tokens. Treat missing
          usage as unknown.
        </p>
      </Panel>
      <Panel title="Server examples">
        <p>
          Running an example sends a live request. Set CONTROLPLANE_API_KEY in
          your server environment.
        </p>
        {Object.entries({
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
        }).map(([title, code]) => (
          <div key={title}>
            <div className="row">
              <h3>{title}</h3>
              <CopyValue value={code} />
            </div>
            <pre>{code}</pre>
          </div>
        ))}
      </Panel>
      <Panel title="Audit and enforcement">
        <p>
          Use a separate audit:read bearer for GET
          /api/events?limit=50&amp;offset=0, GET
          /api/events/&#123;request_id&#125; and GET
          /api/events/&#123;request_id&#125;/verification. Check chain,
          persisted and optional signed_receipt. Obtain the public key from GET
          /api/receipt-public-key and compare against a trusted pin before
          verifying.
        </p>
        <p>
          ALLOW permits the result. MODIFY applies remediation. BLOCK stops it.
          ESCALATE requests review. Never auto-release a held answer. ERROR
          denotes failure.
        </p>
        <p>
          400 / 422 invalid payload · 401 missing or invalid credential · 403
          scope denied · 404 unavailable event · 409 duplicate ID · 429 budget
          exceeded · 502–504 upstream or configuration failure. Inspect the
          ledger before retrying ambiguous failures.
        </p>
      </Panel>
    </>
  );
}
