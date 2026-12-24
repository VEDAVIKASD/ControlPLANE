"""Open a private, no-network local browser using the staged staff application."""

import os
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from staff.stage import stage


def main(check=False):
    if not os.getenv("OPS_TEST_CA"):
        raise SystemExit("Use bash demo/start.sh staff")
    with tempfile.TemporaryDirectory() as folder, pytest.MonkeyPatch.context() as patch:
        target = Path(folder) / "stage"
        stage(target)
        if len([f for f in target.rglob("*") if f.is_file()]) != 12:
            raise RuntimeError("Unexpected staff package")
        sys.path.insert(0, str(target))
        from index import app

        import console.ops
        from console.ops import core, preflight

        # Only the local workstation has the private operator. Never ship it in the artifact.
        console.ops.__path__.append(str(Path("console/ops").resolve()))
        from tests import ops_lab

        origin = "https://staff-demo.invalid"
        patch.setattr(preflight, "ORIGIN", origin)
        patch.setattr(ops_lab, "ORIGIN", origin)
        patch.setattr(ops_lab, "HEAD", {"origin": origin, "x-cp-ops": "1"})
        patch.setattr(ops_lab, "create_app", lambda _ui: app)
        clock = core.now
        with (
            contextmanager(ops_lab.lab)(Path(folder), patch) as env,
            ThreadPoolExecutor(1) as worker,
            sync_playwright() as pw,
        ):
            patch.setattr(core, "now", clock)
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"), headless=check)
            context = browser.new_context(service_workers="block", no_viewport=not check)

            def route(r):
                req = r.request
                if not req.url.startswith(origin + "/"):
                    return r.abort()
                env.client.cookies.clear()
                response = env.client.request(
                    req.method,
                    req.url[len(origin) :],
                    headers=req.all_headers(),
                    content=req.post_data_buffer,
                    follow_redirects=False,
                )
                headers = {
                    k: v
                    for k, v in response.headers.items()
                    if k not in {"transfer-encoding", "content-length", "content-encoding"}
                }
                r.fulfill(status=response.status_code, headers=headers, body=response.content)

            context.route("**/*", route)
            p = context.new_page()
            p.goto(origin + "/ops")

            def button(name):
                return p.get_by_role("button", name=name, exact=True)

            button("Use activation or recovery code").click()
            button("Generate private activation").click()
            digest = p.locator(".digest").inner_text()
            if not re.fullmatch("[0-9a-f]{64}", digest):
                raise RuntimeError("Invalid local digest")
            worker.submit(env.issue, digest=digest).result()
            print(
                "Disposable staff administrator prepared. Choose a new demo password and enroll a temporary authenticator entry. Close this tab to discard the lab.",
                flush=True,
            )
            if check:
                import secrets

                import pyotp

                p.get_by_label("New password").fill(secrets.token_urlsafe(22))
                button("Set up MFA").click()
                secret = p.locator(".ops-secret").inner_text()
                if clock() % 30 > 26:
                    p.wait_for_timeout(4200)
                p.get_by_label("Authenticator code").fill(pyotp.TOTP(secret).now())
                button("Verify and sign in").click()
                for name in ["Overview", "Staff access", "Audit explorer", "Account"]:
                    button(name).click()
                button("Sign out").click()
                button("Use activation or recovery code").wait_for()
                print("Staff rehearsal passed")
            else:
                p.wait_for_event("close", timeout=0)
            browser.close()


if __name__ == "__main__":
    main(sys.argv[1:] == ["--check"])
